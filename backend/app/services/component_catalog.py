import re
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field


class ComponentSpec(BaseModel):
    catalog_id: str
    name: str
    aliases: List[str] = Field(default_factory=list)
    category: str  # microcontroller, sensor, actuator, display, power, passive, ic, communication, other
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    voltage_min: float
    voltage_max: float
    logic_voltage: float  # 5.0 or 3.3
    is_5v_tolerant: bool = False
    current_draw_ma: float  # typical / max operating current
    requires_external_power: bool = False  # e.g., servos, motors
    interfaces: List[str] = Field(default_factory=list)  # GPIO, PWM, I2C, SPI, UART, ANALOG
    i2c_addresses: List[str] = Field(default_factory=list)
    pin_count: Optional[int] = None
    pin_definitions: Dict[str, str] = Field(default_factory=dict)  # pin name -> function/type
    required_libraries: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    datasheet_reference: str
    notes: Optional[str] = None


# Comprehensive built-in catalog of verified hardware specifications
BUILTIN_COMPONENT_CATALOG: Dict[str, ComponentSpec] = {
    # ------------------ MICROCONTROLLERS ------------------
    "arduino_uno": ComponentSpec(
        catalog_id="arduino_uno",
        name="Arduino Uno R3",
        aliases=["arduino uno", "uno", "arduino uno r3", "atmega328p dev board"],
        category="microcontroller",
        manufacturer="Arduino",
        model="Uno R3 (ATmega328P)",
        voltage_min=5.0,
        voltage_max=5.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=50.0,
        requires_external_power=False,
        interfaces=["GPIO", "PWM", "I2C", "SPI", "UART", "ANALOG"],
        pin_count=28,
        pin_definitions={
            "D0": "UART_RX", "D1": "UART_TX",
            "D2": "DIGITAL_IO", "D3": "PWM",
            "D4": "DIGITAL_IO", "D5": "PWM",
            "D6": "PWM", "D7": "DIGITAL_IO",
            "D8": "DIGITAL_IO", "D9": "PWM",
            "D10": "PWM_SPI_SS", "D11": "PWM_SPI_MOSI",
            "D12": "SPI_MISO", "D13": "SPI_SCK_LED",
            "A0": "ANALOG_IN", "A1": "ANALOG_IN",
            "A2": "ANALOG_IN", "A3": "ANALOG_IN",
            "A4": "I2C_SDA_ANALOG", "A5": "I2C_SCL_ANALOG",
            "5V": "POWER_OUT_5V", "3V3": "POWER_OUT_3V3",
            "GND": "GROUND", "VIN": "POWER_IN_7_12V",
        },
        limitations=[
            "Max recommended 20mA per GPIO pin (absolute maximum 40mA).",
            "Total current through all GPIO pins must not exceed 200mA.",
            "5V rail from USB limited to ~500mA total.",
            "Pins D0 and D1 are tied to USB Serial communication.",
        ],
        datasheet_reference="Microchip ATmega328P Datasheet Rev. DS40002061B / Arduino Uno R3 Reference Design",
    ),

    "arduino_nano": ComponentSpec(
        catalog_id="arduino_nano",
        name="Arduino Nano",
        aliases=["arduino nano", "nano", "nano v3"],
        category="microcontroller",
        manufacturer="Arduino",
        model="Nano (ATmega328P)",
        voltage_min=5.0,
        voltage_max=5.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=30.0,
        requires_external_power=False,
        interfaces=["GPIO", "PWM", "I2C", "SPI", "UART", "ANALOG"],
        pin_count=30,
        pin_definitions={
            "D0": "UART_RX", "D1": "UART_TX",
            "D2": "DIGITAL_IO", "D3": "PWM",
            "D4": "DIGITAL_IO", "D5": "PWM",
            "D6": "PWM", "D7": "DIGITAL_IO",
            "D8": "DIGITAL_IO", "D9": "PWM",
            "D10": "PWM_SPI_SS", "D11": "PWM_SPI_MOSI",
            "D12": "SPI_MISO", "D13": "SPI_SCK_LED",
            "A0": "ANALOG_IN", "A1": "ANALOG_IN",
            "A2": "ANALOG_IN", "A3": "ANALOG_IN",
            "A4": "I2C_SDA_ANALOG", "A5": "I2C_SCL_ANALOG",
            "A6": "ANALOG_IN_ONLY", "A7": "ANALOG_IN_ONLY",
            "5V": "POWER_OUT_5V", "3V3": "POWER_OUT_3V3",
            "GND": "GROUND", "VIN": "POWER_IN_7_12V",
        },
        limitations=[
            "Pins A6 and A7 are pure analog inputs; cannot be used as digital outputs.",
            "Max 20mA per GPIO pin.",
        ],
        datasheet_reference="Microchip ATmega328P Datasheet / Arduino Nano Documentation",
    ),

    "esp32_devkit": ComponentSpec(
        catalog_id="esp32_devkit",
        name="ESP32 DevKit V1",
        aliases=["esp32", "esp32 devkit", "esp32-wroom-32", "esp-32"],
        category="microcontroller",
        manufacturer="Espressif",
        model="ESP32-WROOM-32",
        voltage_min=3.0,
        voltage_max=3.6,
        logic_voltage=3.3,
        is_5v_tolerant=False,  # CRITICAL: 5V signals directly into ESP32 GPIO can damage chip!
        current_draw_ma=80.0,  # up to 240mA during WiFi transmission
        requires_external_power=False,
        interfaces=["GPIO", "PWM", "I2C", "SPI", "UART", "ANALOG", "WIFI", "BLE"],
        pin_count=30,
        pin_definitions={
            "GPIO21": "I2C_SDA", "GPIO22": "I2C_SCL",
            "GPIO1": "UART_TX", "GPIO3": "UART_RX",
            "GPIO18": "SPI_SCK", "GPIO19": "SPI_MISO", "GPIO23": "SPI_MOSI", "GPIO5": "SPI_SS",
            "GPIO34": "INPUT_ONLY_ADC", "GPIO35": "INPUT_ONLY_ADC",
            "GPIO36": "INPUT_ONLY_ADC", "GPIO39": "INPUT_ONLY_ADC",
            "3V3": "POWER_OUT_3V3", "VIN": "POWER_IN_5V",
            "GND": "GROUND",
        },
        limitations=[
            "GPIO pins are 3.3V logic ONLY. NOT 5V tolerant! 5V sensors (like HC-SR04 Echo) require voltage divider or level shifter.",
            "GPIO34, 35, 36, 39 are input-only and lack internal pull-up/pull-down resistors.",
            "Strapping pins (GPIO0, 2, 12, 15) impact boot mode if pulled high/low during startup.",
        ],
        datasheet_reference="Espressif Systems ESP32-WROOM-32 Datasheet Rev. 3.4",
    ),

    "raspberry_pi_pico": ComponentSpec(
        catalog_id="raspberry_pi_pico",
        name="Raspberry Pi Pico",
        aliases=["pi pico", "pico", "rp2040", "raspberry pi pico"],
        category="microcontroller",
        manufacturer="Raspberry Pi",
        model="RP2040",
        voltage_min=3.0,
        voltage_max=3.6,
        logic_voltage=3.3,
        is_5v_tolerant=False,
        current_draw_ma=40.0,
        requires_external_power=False,
        interfaces=["GPIO", "PWM", "I2C", "SPI", "UART", "ANALOG"],
        pin_count=40,
        pin_definitions={
            "GP0": "UART0_TX", "GP1": "UART0_RX",
            "GP4": "I2C0_SDA", "GP5": "I2C0_SCL",
            "GP16": "SPI0_RX", "GP17": "SPI0_CS", "GP18": "SPI0_SCK", "GP19": "SPI0_TX",
            "GP26": "ADC0", "GP27": "ADC1", "GP28": "ADC2",
            "3V3": "POWER_OUT_3V3", "VSYS": "POWER_IN_1_8_5_5V", "GND": "GROUND",
        },
        limitations=[
            "3.3V logic only. Inputs are NOT 5V tolerant.",
            "Max GPIO current 12mA recommended.",
        ],
        datasheet_reference="Raspberry Pi RP2040 Datasheet",
    ),

    # ------------------ SENSORS ------------------
    "hc_sr04": ComponentSpec(
        catalog_id="hc_sr04",
        name="HC-SR04 Ultrasonic Distance Sensor",
        aliases=["hc-sr04", "hcsr04", "ultrasonic sensor", "sonar sensor", "ultrasonic distance sensor"],
        category="sensor",
        manufacturer="Generic / Osepp / Dagu",
        model="HC-SR04",
        voltage_min=4.5,
        voltage_max=5.5,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=15.0,
        requires_external_power=False,
        interfaces=["GPIO"],
        pin_count=4,
        pin_definitions={
            "VCC": "POWER_IN_5V",
            "GND": "GROUND",
            "TRIG": "DIGITAL_IN",
            "ECHO": "DIGITAL_OUT_5V",
        },
        required_libraries=[],
        limitations=[
            "Operating voltage is strictly 5V; does not work reliably at 3.3V.",
            "ECHO pin outputs a 5V pulse. Connecting directly to 3.3V microcontrollers (ESP32, Pico, Pi) can damage the GPIO! Use a voltage divider (1k / 2k resistor) on ECHO pin.",
            "Measurement range: 2cm to 400cm, resolution 0.3cm.",
        ],
        datasheet_reference="ElecFreaks HC-SR04 Ultrasonic Sensor User Manual",
    ),

    "dht11": ComponentSpec(
        catalog_id="dht11",
        name="DHT11 Temperature & Humidity Sensor",
        aliases=["dht11", "dht-11", "temperature humidity sensor"],
        category="sensor",
        manufacturer="Aosong",
        model="DHT11",
        voltage_min=3.3,
        voltage_max=5.5,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=2.5,
        requires_external_power=False,
        interfaces=["GPIO"],
        pin_count=4,
        pin_definitions={
            "VCC": "POWER_IN_3_3_TO_5V",
            "GND": "GROUND",
            "DATA": "BIDIRECTIONAL_DIGITAL",
            "NC": "NOT_CONNECTED",
        },
        required_libraries=["DHT sensor library", "Adafruit Unified Sensor"],
        limitations=[
            "Sampling rate max 1 Hz (1 reading per second).",
            "DATA pin requires a 4.7k-10k pull-up resistor to VCC if module doesn't include one.",
            "Humidity range 20-80% (5% accuracy), Temp range 0-50°C (±2°C accuracy).",
        ],
        datasheet_reference="Aosong Electronics DHT11 Humidity & Temperature Sensor Datasheet",
    ),

    "dht22": ComponentSpec(
        catalog_id="dht22",
        name="DHT22 (AM2302) Temperature & Humidity Sensor",
        aliases=["dht22", "dht-22", "am2302"],
        category="sensor",
        manufacturer="Aosong",
        model="AM2302 / DHT22",
        voltage_min=3.3,
        voltage_max=5.5,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=1.5,
        requires_external_power=False,
        interfaces=["GPIO"],
        pin_count=4,
        pin_definitions={
            "VCC": "POWER_IN_3_3_TO_5V",
            "GND": "GROUND",
            "DATA": "BIDIRECTIONAL_DIGITAL",
            "NC": "NOT_CONNECTED",
        },
        required_libraries=["DHT sensor library"],
        limitations=[
            "Sampling rate max 0.5 Hz (every 2 seconds).",
            "DATA pin requires 4.7k-10k pull-up resistor.",
        ],
        datasheet_reference="Aosong Electronics AM2302 / DHT22 Datasheet",
    ),

    "pir_hc_sr501": ComponentSpec(
        catalog_id="pir_hc_sr501",
        name="HC-SR501 PIR Motion Sensor",
        aliases=["pir", "pir sensor", "hc-sr501", "motion sensor", "passive infrared"],
        category="sensor",
        manufacturer="Generic",
        model="HC-SR501",
        voltage_min=4.5,
        voltage_max=20.0,
        logic_voltage=3.3,  # Output signal is 3.3V TTL high/low
        is_5v_tolerant=True,
        current_draw_ma=0.065,  # 65 uA
        requires_external_power=False,
        interfaces=["GPIO"],
        pin_count=3,
        pin_definitions={
            "VCC": "POWER_IN_4_5_TO_20V",
            "OUT": "DIGITAL_OUT_3V3",
            "GND": "GROUND",
        },
        required_libraries=[],
        limitations=[
            "Requires 4.5V-20V on VCC pin, but output is 3.3V logic (safe for both 3.3V and 5V boards).",
            "Requires 30-60 second warm-up time after power-on before output stabilizes.",
        ],
        datasheet_reference="HC-SR501 PIR Motion Detector Module Specification Sheet",
    ),

    "ldr_sensor": ComponentSpec(
        catalog_id="ldr_sensor",
        name="LDR (Photoresistor / Light Sensor)",
        aliases=["ldr", "photoresistor", "light sensor", "photocell"],
        category="sensor",
        manufacturer="Generic",
        model="GL5528",
        voltage_min=0.0,
        voltage_max=30.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.5,
        requires_external_power=False,
        interfaces=["ANALOG"],
        pin_count=2,
        pin_definitions={
            "PIN1": "PASSIVE_TERMINAL",
            "PIN2": "PASSIVE_TERMINAL",
        },
        required_libraries=[],
        limitations=[
            "Passive variable resistor. Requires a voltage divider circuit with a 10k fixed resistor connected to an Analog Input pin.",
        ],
        datasheet_reference="Senba Sensing GL55 Series Photoresistor Datasheet",
    ),

    "potentiometer": ComponentSpec(
        catalog_id="potentiometer",
        name="10k Rotary Potentiometer",
        aliases=["potentiometer", "pot", "10k pot", "variable resistor"],
        category="sensor",
        manufacturer="Bourns / Generic",
        model="10k Rotary",
        voltage_min=0.0,
        voltage_max=5.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.5,
        requires_external_power=False,
        interfaces=["ANALOG"],
        pin_count=3,
        pin_definitions={
            "PIN1_VCC": "POWER_IN_5V",
            "WIPER": "ANALOG_OUT",
            "PIN3_GND": "GROUND",
        },
        required_libraries=[],
        limitations=[
            "Wiper connects to board Analog Input pin (e.g. A0 on Arduino Uno).",
        ],
        datasheet_reference="Bourns Rotary Potentiometer Technical Guide",
    ),

    # ------------------ ACTUATORS ------------------
    "sg90_servo": ComponentSpec(
        catalog_id="sg90_servo",
        name="SG90 Micro Servo Motor",
        aliases=["sg90", "sg-90", "servo", "servo motor", "micro servo"],
        category="actuator",
        manufacturer="TowerPro",
        model="SG90 9g Micro Servo",
        voltage_min=4.8,
        voltage_max=6.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=200.0,  # stall current 650mA!
        requires_external_power=True,  # CRITICAL ELECTRICAL SAFETY RULE
        interfaces=["PWM"],
        pin_count=3,
        pin_definitions={
            "GND_BROWN": "GROUND",
            "VCC_RED": "POWER_IN_5V_EXTERNAL",
            "SIGNAL_ORANGE": "PWM_IN",
        },
        required_libraries=["Servo"],
        limitations=[
            "CRITICAL: Stall current is 650mA. DO NOT power directly from Arduino 5V/USB pin under physical load. Requires external 5V 1A+ power supply.",
            "COMMON GROUND REQUIRED: The external power supply GND MUST be connected to the Arduino GND.",
            "Requires hardware PWM pin (e.g. D9, D10, D6 on Arduino Uno).",
            "Rotation angle: 0 to 180 degrees, operating speed 0.12 sec / 60 degrees.",
        ],
        datasheet_reference="TowerPro SG90 9g Micro Servo Specifications Sheet",
    ),

    "standard_led": ComponentSpec(
        catalog_id="standard_led",
        name="Standard 5mm LED",
        aliases=["led", "5mm led", "red led", "green led", "blue led", "yellow led"],
        category="actuator",
        manufacturer="Generic",
        model="5mm Diffused",
        voltage_min=1.8,
        voltage_max=3.3,
        logic_voltage=5.0,
        is_5v_tolerant=False,
        current_draw_ma=20.0,
        requires_external_power=False,
        interfaces=["GPIO", "PWM"],
        pin_count=2,
        pin_definitions={
            "ANODE_PLUS": "DIGITAL_IN_SERIES_RESISTOR",
            "CATHODE_MINUS": "GROUND",
        },
        required_libraries=[],
        limitations=[
            "CRITICAL: MUST use a current-limiting resistor (220Ω - 330Ω on 5V, 100Ω - 220Ω on 3.3V) in series with the anode or cathode. Direct connection without a resistor will burn out the LED or MCU GPIO pin!",
            "Max continuous forward current is 20-25mA.",
        ],
        datasheet_reference="Standard 5mm Indicator LED Engineering Specification",
    ),

    "active_buzzer": ComponentSpec(
        catalog_id="active_buzzer",
        name="Active 5V Piezo Buzzer",
        aliases=["buzzer", "active buzzer", "piezo buzzer", "beeper"],
        category="actuator",
        manufacturer="Generic",
        model="5V Active Buzzer",
        voltage_min=3.5,
        voltage_max=5.5,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=30.0,
        requires_external_power=False,
        interfaces=["GPIO"],
        pin_count=2,
        pin_definitions={
            "POS_PLUS": "DIGITAL_IN",
            "NEG_MINUS": "GROUND",
        },
        required_libraries=[],
        limitations=[
            "Draws 25-30mA. Safe on Arduino Uno GPIO for brief beeps; for continuous loud alarms, a transistor switch is recommended.",
        ],
        datasheet_reference="Generic Piezo Buzzer Module Datasheet",
    ),

    "l298n_motor_driver": ComponentSpec(
        catalog_id="l298n_motor_driver",
        name="L298N Dual H-Bridge Motor Driver Module",
        aliases=["l298n", "l298", "motor driver", "dual h-bridge", "h-bridge"],
        category="motor_driver",
        manufacturer="STMicroelectronics / Generic Module",
        model="L298N",
        voltage_min=5.0,
        voltage_max=35.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=36.0,  # logic current; motor current up to 2A per channel!
        requires_external_power=True,
        interfaces=["GPIO", "PWM"],
        pin_count=10,
        pin_definitions={
            "IN1": "DIGITAL_IN", "IN2": "DIGITAL_IN",
            "IN3": "DIGITAL_IN", "IN4": "DIGITAL_IN",
            "ENA": "PWM_SPEED_A", "ENB": "PWM_SPEED_B",
            "12V_POWER": "MOTOR_POWER_IN_7_35V",
            "GND": "COMMON_GROUND",
            "5V_LOGIC": "LOGIC_POWER",
        },
        required_libraries=[],
        limitations=[
            "Requires external battery/power supply for motors (6V-12V).",
            "Common ground between Arduino GND and L298N GND is mandatory.",
        ],
        datasheet_reference="STMicroelectronics L298 Dual Full-Bridge Driver Datasheet",
    ),

    # ------------------ DISPLAYS ------------------
    "ssd1306_oled": ComponentSpec(
        catalog_id="ssd1306_oled",
        name="SSD1306 0.96\" I2C OLED Display (128x64)",
        aliases=["oled", "ssd1306", "oled display", "0.96 oled", "i2c oled"],
        category="display",
        manufacturer="Solomon Systech / Generic",
        model="SSD1306 128x64",
        voltage_min=3.3,
        voltage_max=5.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=20.0,
        requires_external_power=False,
        interfaces=["I2C"],
        i2c_addresses=["0x3C", "0x3D"],
        pin_count=4,
        pin_definitions={
            "VCC": "POWER_IN_3_3_TO_5V",
            "GND": "GROUND",
            "SCL": "I2C_CLOCK",
            "SDA": "I2C_DATA",
        },
        required_libraries=["Adafruit_SSD1306", "Adafruit_GFX"],
        limitations=[
            "Connects to hardware I2C pins (A4=SDA, A5=SCL on Arduino Uno; GPIO21=SDA, GPIO22=SCL on ESP32).",
            "Default I2C address is usually 0x3C.",
        ],
        datasheet_reference="Solomon Systech SSD1306 OLED Controller Datasheet",
    ),

    "lcd_1602_i2c": ComponentSpec(
        catalog_id="lcd_1602_i2c",
        name="16x2 Character LCD with I2C Backpack",
        aliases=["lcd", "1602 lcd", "i2c lcd", "16x2 lcd", "lcd display"],
        category="display",
        manufacturer="Hitachi HD44780 + PCF8574 Backpack",
        model="LCD1602 I2C",
        voltage_min=4.5,
        voltage_max=5.5,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=50.0,  # with backlight on
        requires_external_power=False,
        interfaces=["I2C"],
        i2c_addresses=["0x27", "0x3F"],
        pin_count=4,
        pin_definitions={
            "VCC": "POWER_IN_5V",
            "GND": "GROUND",
            "SDA": "I2C_DATA",
            "SCL": "I2C_CLOCK",
        },
        required_libraries=["LiquidCrystal_I2C"],
        limitations=[
            "Requires 5V for clear character contrast (backlight and HD44780 controller operate at 5V).",
            "Default I2C address is typically 0x27 or 0x3F.",
        ],
        datasheet_reference="NXP PCF8574 Remote 8-Bit I/O Expander & HD44780 LCD Datasheet",
    ),

    # ------------------ PASSIVES & WIRING ------------------
    "resistor_220": ComponentSpec(
        catalog_id="resistor_220",
        name="220Ω Resistor (1/4W)",
        aliases=["220 resistor", "220 ohm resistor", "220r", "220 ohm", "resistor"],
        category="passive",
        manufacturer="Generic",
        model="Carbon Film 220 Ohm 5%",
        voltage_min=0.0,
        voltage_max=250.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.0,
        requires_external_power=False,
        interfaces=["PASSIVE"],
        pin_count=2,
        pin_definitions={"PIN1": "PASSIVE", "PIN2": "PASSIVE"},
        required_libraries=[],
        limitations=["Current limiting resistor for standard 5mm LEDs on 5V supply."],
        datasheet_reference="Standard Through-Hole Carbon Film Resistor Specifications",
    ),

    "resistor_10k": ComponentSpec(
        catalog_id="resistor_10k",
        name="10kΩ Resistor (1/4W)",
        aliases=["10k resistor", "10k ohm resistor", "10k", "10k ohm", "pullup resistor"],
        category="passive",
        manufacturer="Generic",
        model="Carbon Film 10k Ohm 5%",
        voltage_min=0.0,
        voltage_max=250.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.0,
        requires_external_power=False,
        interfaces=["PASSIVE"],
        pin_count=2,
        pin_definitions={"PIN1": "PASSIVE", "PIN2": "PASSIVE"},
        required_libraries=[],
        limitations=["Standard pull-up / pull-down resistor or voltage divider with LDR."],
        datasheet_reference="Standard Through-Hole Carbon Film Resistor Specifications",
    ),

    "push_button": ComponentSpec(
        catalog_id="push_button",
        name="Tactile Push Button Switch",
        aliases=["button", "push button", "tactile switch", "switch", "momentary button"],
        category="sensor",
        manufacturer="Generic",
        model="6x6mm Tactile Switch",
        voltage_min=0.0,
        voltage_max=12.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.0,
        requires_external_power=False,
        interfaces=["GPIO"],
        pin_count=4,
        pin_definitions={"PIN1": "TERMINAL_A", "PIN2": "TERMINAL_B"},
        required_libraries=[],
        limitations=["Use with board internal INPUT_PULLUP to eliminate external pull-up resistor."],
        datasheet_reference="Standard 6x6 Tactile Switch Specification Sheet",
    ),

    "breadboard": ComponentSpec(
        catalog_id="breadboard",
        name="Solderless Breadboard (400 / 830 Points)",
        aliases=["breadboard", "half breadboard", "full breadboard", "solderless breadboard"],
        category="passive",
        manufacturer="Generic",
        model="400-Point Solderless",
        voltage_min=0.0,
        voltage_max=36.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.0,
        requires_external_power=False,
        interfaces=["PHYSICAL"],
        pin_count=0,
        pin_definitions={},
        required_libraries=[],
        limitations=["Do not pass currents above 1.5A through breadboard power rails."],
        datasheet_reference="Standard Solderless Breadboard Mechanical Spec",
    ),

    "jumper_wires": ComponentSpec(
        catalog_id="jumper_wires",
        name="Jumper Wires (M-M / M-F / F-F)",
        aliases=["jumper wires", "jumpers", "dupont wires", "connecting wires", "wires"],
        category="passive",
        manufacturer="Generic",
        model="24-28 AWG Dupont",
        voltage_min=0.0,
        voltage_max=48.0,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.0,
        requires_external_power=False,
        interfaces=["PHYSICAL"],
        pin_count=0,
        pin_definitions={},
        required_libraries=[],
        limitations=["Max current capacity ~1A per wire."],
        datasheet_reference="Standard Dupont Ribbon Jumper Wire Specification",
    ),

    "external_power_5v": ComponentSpec(
        catalog_id="external_power_5v",
        name="External 5V 2A Power Supply",
        aliases=["external power", "5v power supply", "battery pack", "5v adapter", "servo power supply"],
        category="power",
        manufacturer="Generic",
        model="5V 2A DC Regulated Supply",
        voltage_min=5.0,
        voltage_max=5.2,
        logic_voltage=5.0,
        is_5v_tolerant=True,
        current_draw_ma=0.0,
        requires_external_power=False,
        interfaces=["POWER"],
        pin_count=2,
        pin_definitions={"5V_PLUS": "DC_OUTPUT_5V", "GND_MINUS": "COMMON_GROUND"},
        required_libraries=[],
        limitations=[
            "Mandatory for high-current loads like multiple servos or DC motors.",
            "Must share common ground with microcontroller board.",
        ],
        datasheet_reference="Regulated 5V DC Switching Power Supply Specification",
    ),
}


class ComponentCatalogService:
    """Service to search, normalize, and match user components against verified hardware records."""

    @classmethod
    def find_match(cls, query: str) -> Optional[ComponentSpec]:
        """Matches a raw user component string to a catalog specification."""
        clean = query.strip().lower()
        if not clean:
            return None

        # 1. Exact catalog_id or alias match
        for spec in BUILTIN_COMPONENT_CATALOG.values():
            if clean == spec.catalog_id or clean == spec.name.lower():
                return spec
            for alias in spec.aliases:
                if clean == alias.lower():
                    return spec

        # 2. Substring / Token regex match
        tokens = set(re.findall(r"\b[a-z0-9\-_]{2,}\b", clean))
        best_match: Optional[ComponentSpec] = None
        best_score = 0

        for spec in BUILTIN_COMPONENT_CATALOG.values():
            score = 0
            spec_tokens = set(re.findall(r"\b[a-z0-9\-_]{2,}\b", spec.name.lower()))
            for alias in spec.aliases:
                spec_tokens.update(re.findall(r"\b[a-z0-9\-_]{2,}\b", alias.lower()))

            matched = tokens.intersection(spec_tokens)
            score = len(matched)

            # Heuristics for critical terms
            if "servo" in tokens and "servo" in spec_tokens:
                score += 3
            if ("ultrasonic" in tokens or "sr04" in tokens) and "hc_sr04" == spec.catalog_id:
                score += 4
            if "uno" in tokens and "arduino_uno" == spec.catalog_id:
                score += 4
            if "esp32" in tokens and "esp32_devkit" == spec.catalog_id:
                score += 4
            if "oled" in tokens and "ssd1306_oled" == spec.catalog_id:
                score += 4
            if "dht11" in tokens and "dht11" == spec.catalog_id:
                score += 4
            if "dht22" in tokens and "dht22" == spec.catalog_id:
                score += 4

            if score > best_score and score >= 2:
                best_score = score
                best_match = spec

        return best_match

    @classmethod
    def list_all(cls) -> List[ComponentSpec]:
        return list(BUILTIN_COMPONENT_CATALOG.values())

    @classmethod
    def get_by_id(cls, catalog_id: str) -> Optional[ComponentSpec]:
        return BUILTIN_COMPONENT_CATALOG.get(catalog_id)
