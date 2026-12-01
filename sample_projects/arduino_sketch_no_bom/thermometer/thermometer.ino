#include <DHT.h>

#define DHT_PIN 2
#define LED_PIN 13

DHT dht(DHT_PIN, DHT22);

void setup() {
  pinMode(LED_PIN, OUTPUT);
  dht.begin();
  Serial.begin(9600);
}

void loop() {
  float t = dht.readTemperature();
  digitalWrite(LED_PIN, t > 30 ? HIGH : LOW);
  Serial.println(t);
  delay(2000);
}
