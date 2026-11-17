#include <Arduino.h>

// Note: Pin mismatch! BOM specifies Pin 9 for PWM, code configures Pin 5.
#define MOTOR_PWM_PIN 5

void setup() {
    pinMode(MOTOR_PWM_PIN, OUTPUT);
    Serial.begin(9600);
    Serial.println("Robot Controller Initialized");
}

void loop() {
    analogWrite(MOTOR_PWM_PIN, 128);
    delay(1000);
}
