/*
  ESP32 + ADS1115 - Lettura 2x Vdc - DS18B20 (Pressione + Portata + Temperatura)
  ------------------------------------------------------
  Input segnale: 0.6 Vdc … 3.3 Vdc
  Invia dati via seriale USB a 115200 baud

  Formato CSV:
    timestamp_ms,pressione_bar,portata_Nl_min,voltage_p_V,voltage_f_V

  Codici di fault:
    -999.0  → segnale sotto 0.50 V  (cavo interrotto / sensore spento)
    -998.0  → segnale sopra 3.40 V  (overrange)
*/

#include <Wire.h>
#include <Adafruit_ADS1X15.h>
#include <OneWire.h>
#include <DallasTemperature.h>

Adafruit_ADS1115 ads;

#define ONE_WIRE_BUS 14
OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);
													
													 
													 

// Range e soglie (invariati)
const float PRESSURE_MIN = 0.0;
const float PRESSURE_MAX = 16.0;
const float FLOW_MIN     = 0.0;
const float FLOW_MAX     = 3000.0;

const float V_MIN_VALID    = 0.50;
const float V_MAX_VALID    = 3.40;
const float V_SCALE_MIN_F  = 0.595;
const float V_SCALE_MAX_F  = 2.97;
const float V_SCALE_MIN_P  = 0.578;
const float V_SCALE_MAX_P  = 2.905;

const unsigned long SEND_INTERVAL = 100;

unsigned long lastSendTime = 0;
int32_t sum0 = 0;
int32_t sum1 = 0;
uint32_t sampleCount = 0;

// Fattore di conversione ADS1115 @ GAIN_ONE (±4.096 V)
// 1 LSB = 0.125 mV = 0.000125 V																					
const float ADS_LSB = 0.000125f;

// --- Temperatura ---
float lastTemperature = -127.0;
unsigned long lastTempRequest = 0;
const unsigned long TEMP_INTERVAL = 250;   // chiediamo una nuova conversione ogni 250 ms

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 2000);

  // I2C standard ESP32: SDA=21, SCL=22
  Wire.begin(21, 22);

  // GAIN_ONE → range ±4.096 V (perfetto per 0-3.3 V)
  ads.setGain(GAIN_ONE);

  if (!ads.begin(0x48)) {               // indirizzo standard ADS1115
    // Stampa l'errore periodicamente così viene sempre intercettato
    // anche se la GUI si connette dopo l'avvio (o se il reset DTR fallisce)
    while (true) {
      Serial.println("Errore: ADS1115 non trovata!");
      delay(2000);
    }
  }

  sensors.begin();
  sensors.setResolution(10);                 // ~188 ms
  sensors.setWaitForConversion(false);       // non blocca mai

  // Prima richiesta
  sensors.requestTemperatures();
  lastTempRequest = millis();

  delay(500);
  Serial.println("ESP32 AirFlowTrace (AD1115 + DS18B20)");
}

/**
 * Mappa tensione → valore fisico con gestione fault.
 * Ritorna -999.0 (sottorange) o -998.0 (overrange) se fuori limiti.
 */
float mapVoltage(float voltage,float v_scale_min, float v_scale_max, float minVal, float maxVal) {
  if (voltage < V_MIN_VALID) return -999.0f;   // cavo / sensore scollegato
  if (voltage > V_MAX_VALID) return -998.0f;   // overrange

  // Mappatura lineare 0.6 V … 3.3 V → minVal … maxVal
  float ratio = (voltage - v_scale_min) / (v_scale_max - v_scale_min);
  // Clamp per sicurezza (eventuali piccole variazioni di calibrazione)
  if (ratio < 0.0f) ratio = 0.0f;
  if (ratio > 1.0f) ratio = 1.0f;

  return minVal + ratio * (maxVal - minVal);
}

void loop() {
  // Campionamento continuo ADS1115
  sum0 += ads.readADC_SingleEnded(0);   // A0 = Pressione
  sum1 += ads.readADC_SingleEnded(1);   // A1 = Portata
  sampleCount++;

											   
  unsigned long now = millis();

  // --- Gestione temperatura (ogni 250 ms) ---
  if (now - lastTempRequest >= TEMP_INTERVAL) {
    // 1. Leggo il risultato della conversione precedente
    lastTemperature = sensors.getTempCByIndex(0)+1.8;//Aggiunta correzione manuale

    // 2. Solo adesso richiedo una nuova conversione
    sensors.requestTemperatures();
    lastTempRequest = now;
  }

  // --- Invio dati ogni 100 ms ---
  if (now - lastSendTime >= SEND_INTERVAL) {
	
																			   
    if (sampleCount > 0) {
      float voltP = (sum0 / (float)sampleCount) * ADS_LSB;
      float voltF = (sum1 / (float)sampleCount) * ADS_LSB;

      float pressure = mapVoltage(voltP, V_SCALE_MIN_P, V_SCALE_MAX_P, PRESSURE_MIN, PRESSURE_MAX);
      float flow     = mapVoltage(voltF, V_SCALE_MIN_F, V_SCALE_MAX_F, FLOW_MIN, FLOW_MAX);

      // Trasmissione Seriale
      Serial.printf("%lu,%.3f,%.2f,%.3f,%.3f,%.2f\n",
                    now,
                    pressure,
                    flow,
                    voltP,
                    voltF,
                    lastTemperature);
    }

    // Reset per il prossimo intervallo
    sum0 = 0;
    sum1 = 0;
    sampleCount = 0;
    lastSendTime += SEND_INTERVAL;
  }
}
