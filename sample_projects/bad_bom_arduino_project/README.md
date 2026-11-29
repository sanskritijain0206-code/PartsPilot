# Arduino Robot Controller

Embedded controller firmware targeting Arduino Uno R3 via PlatformIO.

## Hardware Specifications

- Drives the L298N motor controller PWM signal on Pin 9.
- Streams diagnostic telemetry over Serial at 9600 baud.
- Reads barometric pressure from the BMP280 sensor over I2C.
