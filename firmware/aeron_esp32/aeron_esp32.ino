/* AERON classroom controller: existing relays, switches, LCD and optional PZEM. */
#include <Arduino.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include "secrets.h"
#define TOPIC_PREFIX "classroom"
#define RELAY_ACTIVE_LOW true
#define FAN_PIN 26
#define LIGHT1_PIN 27
#define LIGHT2_PIN 25
#define PZEM_RX 16
#define PZEM_TX 17
#define ENABLE_PZEM 0
#if ENABLE_PZEM
#include <PZEM004Tv30.h>
PZEM004Tv30 pzem(Serial2,PZEM_RX,PZEM_TX);
#endif
#ifndef MQTT_USE_TLS
#define MQTT_USE_TLS 1
#endif
#if MQTT_USE_TLS
WiFiClientSecure transport;
#else
WiFiClient transport;
#endif
PubSubClient mqtt(transport);
const char* ids[]={"fan1","light1","light2"};
const int pins[]={FAN_PIN,LIGHT1_PIN,LIGHT2_PIN};
const uint8_t switchPins[]={18,19,23};
bool states[]={false,false,false}, dirty[]={true,true,true};
bool rawSwitch[3],stableSwitch[3];
unsigned long changed[3];
unsigned long lastTelemetry=0,lastEnergy=0,lastReconnect=0,lastWiFi=0;
LiquidCrystal_I2C lcd(0x27,16,2);
void updateLCD(){
 char line[17];
 snprintf(line,sizeof(line),"Fan:%-3s L1:%-3s  ",states[0]?"ON":"OFF",states[1]?"ON":"OFF");
 lcd.setCursor(0,0);lcd.print(line);
 snprintf(line,sizeof(line),"L2:%-3s %-9s",states[2]?"ON":"OFF",mqtt.connected()?"MQTT OK":(WiFi.status()==WL_CONNECTED?"MQTT OFF":"WIFI OFF"));
 lcd.setCursor(0,1);lcd.print(line);
}
int relayLevel(bool on){return RELAY_ACTIVE_LOW?(on?LOW:HIGH):(on?HIGH:LOW);}
void publishState(int i){String t=String(TOPIC_PREFIX)+"/"+ids[i]+"/state";dirty[i]=!mqtt.publish(t.c_str(),states[i]?"ON":"OFF",true);}
void setRelay(int i,bool on){states[i]=on;digitalWrite(pins[i],relayLevel(on));dirty[i]=true;Serial.printf("Relay %s: %s\n",ids[i],on?"ON":"OFF");if(mqtt.connected())publishState(i);updateLCD();}
void callback(char* topic,byte* payload,unsigned int length){String t(topic),v;for(unsigned int i=0;i<length;i++)v+=(char)payload[i];v.trim();for(int i=0;i<3;i++){if(t==String(TOPIC_PREFIX)+"/"+ids[i]){if(v=="ON")setRelay(i,true);else if(v=="OFF")setRelay(i,false);}}}
void handleSwitches(){unsigned long now=millis();for(int i=0;i<3;i++){bool raw=digitalRead(switchPins[i])==LOW;if(raw!=rawSwitch[i]){rawSwitch[i]=raw;changed[i]=now;}if(now-changed[i]>=35 && stableSwitch[i]!=raw){stableSwitch[i]=raw;Serial.printf("Switch %d: %s\n",i+1,raw?"ON":"OFF");setRelay(i,raw);}}}
void connectMqtt(){
 if(WiFi.status()!=WL_CONNECTED)return;
 Serial.println("Connecting to MQTT...");
 String cid="aeron-esp32-"+String((uint32_t)ESP.getEfuseMac(),HEX);
 String will=String(TOPIC_PREFIX)+"/status";
 if(mqtt.connect(cid.c_str(),MQTT_USER,MQTT_PASSWORD,will.c_str(),1,true,"offline")){
  for(int i=0;i<3;i++){String t=String(TOPIC_PREFIX)+"/"+ids[i];if(!mqtt.subscribe(t.c_str(),1)){Serial.println("MQTT subscribe send failed");transport.stop();return;}}
  mqtt.publish(will.c_str(),"online",true);for(int i=0;i<3;i++)publishState(i);
  Serial.println("MQTT CONNECTED");
 }
 Serial.printf("MQTT state: %d\n",mqtt.state());
}
void setup(){
 Serial.begin(115200);
 Serial.println("\nAERON SMART CLASSROOM SYSTEM - Starting");
 for(int i=0;i<3;i++){digitalWrite(pins[i],relayLevel(false));pinMode(pins[i],OUTPUT);pinMode(switchPins[i],INPUT_PULLUP);rawSwitch[i]=stableSwitch[i]=digitalRead(switchPins[i])==LOW;changed[i]=millis();states[i]=stableSwitch[i];digitalWrite(pins[i],relayLevel(states[i]));}
 Serial.println("Relay and switch GPIO initialized");
 Wire.begin(21,22);Serial.println("Initializing LCD...");lcd.init();lcd.backlight();Serial.println("LCD initialization returned");
#if MQTT_USE_TLS
 transport.setCACert(MQTT_ROOT_CA);
#endif
 mqtt.setServer(MQTT_HOST,MQTT_PORT);mqtt.setCallback(callback);mqtt.setBufferSize(512);mqtt.setSocketTimeout(2);mqtt.setKeepAlive(15);
 WiFi.mode(WIFI_STA);WiFi.setAutoReconnect(true);WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
 Serial.printf("Connecting to WiFi: %s\n",WIFI_SSID);Serial.printf("MQTT server: %s:%d (TLS=%d)\n",MQTT_HOST,MQTT_PORT,MQTT_USE_TLS);
 lastWiFi=millis();updateLCD();
}
void loop(){
 handleSwitches();unsigned long now=millis();
 static unsigned long lastDebug=0;
 if(now-lastDebug>=5000){lastDebug=now;Serial.println("------------------------------");Serial.printf("WiFi: %s (status %d)\n",WiFi.status()==WL_CONNECTED?"CONNECTED":"DISCONNECTED",(int)WiFi.status());if(WiFi.status()==WL_CONNECTED){Serial.print("IP address: ");Serial.println(WiFi.localIP());Serial.printf("RSSI: %d dBm\n",WiFi.RSSI());}Serial.printf("MQTT: %s (state %d)\n",mqtt.connected()?"CONNECTED":"DISCONNECTED",mqtt.state());for(int i=0;i<3;i++)Serial.printf("%s: %s\n",ids[i],states[i]?"ON":"OFF");}
 if(WiFi.status()!=WL_CONNECTED){if(now-lastWiFi>=10000){lastWiFi=now;Serial.println("Retrying WiFi...");WiFi.reconnect();}}
 else if(!mqtt.connected()&&now-lastReconnect>=5000){lastReconnect=now;connectMqtt();}
 if(mqtt.connected()){mqtt.loop();for(int i=0;i<3;i++)if(dirty[i])publishState(i);}
 static unsigned long lastLCD=0;if(now-lastLCD>=500){lastLCD=now;updateLCD();}
 if(mqtt.connected()&&now-lastTelemetry>=30000){lastTelemetry=now;char b[160];snprintf(b,sizeof(b),"{\"rssi\":%d,\"uptime_s\":%lu,\"heap\":%u}",WiFi.RSSI(),now/1000,ESP.getFreeHeap());mqtt.publish((String(TOPIC_PREFIX)+"/telemetry").c_str(),b,false);}
#if ENABLE_PZEM
 if(mqtt.connected()&&now-lastEnergy>=10000){lastEnergy=now;float v=pzem.voltage(),a=pzem.current(),w=pzem.power(),k=pzem.energy();if(!isnan(v)&&!isnan(a)&&!isnan(w)&&!isnan(k)){char b[180];snprintf(b,sizeof(b),"{\"voltage\":%.2f,\"current\":%.3f,\"power\":%.2f,\"energy_kwh\":%.4f}",v,a,w,k);mqtt.publish((String(TOPIC_PREFIX)+"/energy").c_str(),b,false);}}
#endif
 delay(5);
}
