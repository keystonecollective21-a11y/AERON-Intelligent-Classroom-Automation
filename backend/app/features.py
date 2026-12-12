"""Aeron upgrade API: users, intelligent automation, analytics and exports."""
from datetime import date, timedelta
from io import BytesIO, StringIO
import csv, json, statistics
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from . import db
from .auth import require_auth
from .security import current_user, admin_user, control_user, hash_password
from .config import settings

router = APIRouter(prefix='/api', tags=['Aeron upgrade'])

class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r'^[a-zA-Z0-9_.-]+$')
    password: str = Field(min_length=10, max_length=128)
    role: str = Field(pattern='^(admin|teacher|viewer)$')

@router.get('/me')
async def me(user=Depends(current_user)):
    return {'id': user['id'], 'username': user['username'], 'role': user['role']}

@router.get('/users')
async def users(_: dict = Depends(admin_user)):
    async with db.pool.connection() as c:
        rows = await (await c.execute('SELECT id,username,role,active,created_at FROM app_users ORDER BY id')).fetchall()
    return {'users': rows}

@router.post('/users', status_code=201)
async def create_user(body: UserIn, _: dict = Depends(admin_user)):
    async with db.pool.connection() as c:
        try:
            row = await (await c.execute('INSERT INTO app_users(username,password_hash,role) VALUES(%s,%s,%s) RETURNING id,username,role,active', (body.username,hash_password(body.password),body.role))).fetchone()
        except Exception as e:
            if 'unique' in str(e).lower(): raise HTTPException(409,'Username already exists.') from None
            raise
    return row

@router.patch('/users/{user_id}/active')
async def set_user_active(user_id: int, active: bool, _: dict = Depends(admin_user)):
    async with db.pool.connection() as c:
        row = await (await c.execute('UPDATE app_users SET active=%s WHERE id=%s RETURNING id,username,active',(active,user_id))).fetchone()
    if not row: raise HTTPException(404,'User not found.')
    return row

@router.get('/energy/forecast')
async def energy_forecast(days: int = Query(30, ge=7, le=180), _: dict = Depends(current_user)):
    async with db.pool.connection() as c:
        rows = await (await c.execute("SELECT date_trunc('day',recorded_at)::date AS day, max(energy_kwh)-min(energy_kwh) AS used FROM energy_readings WHERE recorded_at >= now() - (%s * interval '1 day') AND energy_kwh IS NOT NULL GROUP BY 1 ORDER BY 1", (days,))).fetchall()
    values = [max(0.0,float(r['used'])) for r in rows if r['used'] is not None]
    if len(values) < 3:
        return {'available':False,'reason':'At least three days of real PZEM meter history are required.','days_observed':len(values)}
    # Least-squares linear trend over daily measured kWh. Never fabricate historical readings.
    n=len(values); xs=list(range(n)); xm=statistics.mean(xs); ym=statistics.mean(values)
    denom=sum((x-xm)**2 for x in xs) or 1
    slope=sum((x-xm)*(y-ym) for x,y in zip(xs,values))/denom
    intercept=ym-slope*xm
    forecast=[round(max(0,intercept+slope*x),3) for x in range(n,n+7)]
    return {'available':True,'method':'least-squares linear trend','days_observed':n,'average_daily_kwh':round(ym,3),'next_7_days_kwh':forecast,'estimated_next_7_days_total_kwh':round(sum(forecast),3),'warning':'Forecast is an estimate from measured meter history, not a utility bill or guaranteed consumption.'}

async def _energy_rows(hours: int):
    async with db.pool.connection() as c:
        return await (await c.execute('SELECT recorded_at,voltage_v,current_a,power_w,energy_kwh FROM energy_readings WHERE recorded_at >= now() - (%s * interval \'1 hour\') ORDER BY recorded_at',(hours,))).fetchall()

@router.get('/reports/energy.csv')
async def energy_csv(hours: int=Query(720,ge=1,le=8760), _: dict=Depends(current_user)):
    rows=await _energy_rows(hours); out=StringIO(); w=csv.writer(out)
    w.writerow(['Recorded at','Voltage V','Current A','Power W','Energy kWh'])
    for r in rows: w.writerow([r['recorded_at'],r['voltage_v'],r['current_a'],r['power_w'],r['energy_kwh']])
    return StreamingResponse(iter([out.getvalue()]),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=aeron-energy-report.csv'})

@router.get('/reports/energy.xlsx')
async def energy_xlsx(hours: int=Query(720,ge=1,le=8760), _: dict=Depends(current_user)):
    try: from openpyxl import Workbook
    except ImportError: raise HTTPException(501,'Install openpyxl to enable Excel reports.') from None
    rows=await _energy_rows(hours); wb=Workbook(); ws=wb.active; ws.title='Energy readings'
    ws.append(['Recorded at','Voltage (V)','Current (A)','Power (W)','Energy (kWh)'])
    for r in rows: ws.append([r['recorded_at'].isoformat(),r['voltage_v'],r['current_a'],r['power_w'],r['energy_kwh']])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width=min(28,max(14,max(len(str(x.value or '')) for x in col)+2))
    b=BytesIO(); wb.save(b); b.seek(0)
    return StreamingResponse(b,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=aeron-energy-report.xlsx'})

@router.get('/reports/energy.pdf')
async def energy_pdf(hours: int=Query(720,ge=1,le=8760), _: dict=Depends(current_user)):
    try: from reportlab.lib import colors; from reportlab.lib.pagesizes import A4; from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle; from reportlab.lib.styles import getSampleStyleSheet
    except ImportError: raise HTTPException(501,'Install reportlab to enable PDF reports.') from None
    rows=await _energy_rows(hours); b=BytesIO(); doc=SimpleDocTemplate(b,pagesize=A4); styles=getSampleStyleSheet()
    data=[['Recorded at','Voltage V','Current A','Power W','Energy kWh']]
    data += [[str(r['recorded_at']),str(r['voltage_v'] or ''),str(r['current_a'] or ''),str(r['power_w'] or ''),str(r['energy_kwh'] or '')] for r in rows[-500:]]
    table=Table(data,repeatRows=1); table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#123047')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.25,colors.grey),('FONTSIZE',(0,0),(-1,-1),7),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eef4f7')])]))
    doc.build([Paragraph('Aeron – Energy Monitoring Report',styles['Title']),Paragraph(f'Last {hours} hours · {len(rows)} measured readings',styles['Normal']),Spacer(1,12),table])
    b.seek(0); return StreamingResponse(b,media_type='application/pdf',headers={'Content-Disposition':'attachment; filename=aeron-energy-report.pdf'})
