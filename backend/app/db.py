from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

pool: AsyncConnectionPool | None = None


async def open_pool(url: str) -> None:
    global pool
    pool = AsyncConnectionPool(
        url,
        min_size=1,
        max_size=5,
        max_idle=240,  # Neon closes idle connections; recycle before that
        kwargs={"row_factory": dict_row},
        check=AsyncConnectionPool.check_connection,
        open=False,
    )
    await pool.open(wait=True, timeout=30)


async def close_pool() -> None:
    if pool:
        await pool.close()
