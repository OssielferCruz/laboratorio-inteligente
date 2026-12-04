# Diagramas Técnicos y Referencia para EasyEDA

Esta carpeta contiene los diagramas editables en formato Mermaid (`.mmd`) derivados del Informe Técnico:

1. `arquitectura_capas.mmd`: Arquitectura de 6 capas del sistema.
2. `flujo_datos.mmd`: Flujo de datos de extremo a extremo, validación en dos niveles (RF-02) y motor de alertas (RF-05).
3. `modelo_er.mmd`: Modelo Entidad-Relación de las 6 tablas en PostgreSQL 16 (Anexo C).
4. `hardware_referencia_esp32.mmd`: Topología y pinout de los 3 nodos ESP32 de referencia (Anexo A).

## Guía de trazado en EasyEDA (Anexo A)

Dado que los archivos nativos `.json` de EasyEDA dependen de los UUIDs internos de símbolos de la librería en la nube de EasyEDA (LCSC/EasyEDA Standard/Pro), el trazado eléctrico formal debe realizarse directamente en EasyEDA siguiendo esta tabla exacta de conexiones (Anexo A):

| Nodo | Módulo / Dispositivo | Pin Módulo | Pin ESP32 DevKit V1 | Notas Técnicas |
| :--- | :--- | :--- | :--- | :--- |
| Ambiental (x3) | Sensirion SHT31-D | VIN / GND | 3V3 / GND | Alimentar módulo a 3.3 V estable; fuente externa 5 V al pin VIN del ESP32. |
| Ambiental (x3) | Sensirion SHT31-D | SDA / SCL | GPIO 21 / GPIO 22 | Bus I2C estándar con resistencias pull-up de 4.7 kΩ. |
| Ocupación (x1) | VL53L1X #1 (Exterior) | SDA / SCL / XSHUT | GPIO 21 / 22 / GPIO 18 | XSHUT dedicado para encender primero y reasignar dirección I2C a `0x30`. |
| Ocupación (x1) | VL53L1X #2 (Interior) | SDA / SCL / XSHUT | GPIO 21 / 22 / GPIO 19 | XSHUT dedicado para encender segundo y reasignar dirección I2C a `0x31`. |
| Ocupación (x1) | Radar HLK-LD2410C | TX / RX / VCC / GND | GPIO 16 / 17 / 5V / GND | UART2 a 256,000 bps (cruzar TX->RX2 y RX->TX2). |
| Eléctrico (x1) | Transceptor XY-485 / MAX485 | RXD / TXD / VCC / GND | GPIO 17 / 16 / 3V3 / GND | Control automático en XY-485; si se usa MAX485 cablear DE/RE a GPIO 4. |
| Eléctrico (x1) | Bus Modbus RTU (SDM120 / PZEM) | A (+) / B (-) | Salidas A / B RS485 | Par trenzado apantallado con resistencia terminadora de 120 Ω y fusible en 120 V AC. |
