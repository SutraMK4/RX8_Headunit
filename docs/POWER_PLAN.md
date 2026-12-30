# Power in the car: on with the key, clean shutdown without it

Status: designed, software tested with a simulated signal. Not yet wired in the car.

![Wiring](power_wiring.svg)

## How it works

| Time | What happens |
|---|---|
| Key on | ACC closes the main relay K1, the Pi boots |
| A few seconds later | GPIO27 closes the hold relay K2, which keeps K1 closed |
| Key off, 0 s | K2 keeps the power on. The Pi sees the signal disappear |
| 2 s | The screen goes dark (the factory screen closes at key-out) |
| 10 s | Still off: the Pi shuts down (engine cranking is shorter than 10 s) |
| ~25 s | The Pi is off, GPIO27 drops, K2 and K1 open, the power is cut |

Key back on during the shutdown: ACC keeps K1 closed, so the power never goes
away. A wake alarm starts the Pi again about 50 s after key-off.

No timer relay: the power is cut when the Pi is finished, not after a fixed time.

## Parts

| Part | Notes |
|---|---|
| K1: car relay 12 V, 30 A, make contact, without built-in diode | e.g. FiC FRC5BA-DC12V, coil 80 Ohm |
| K2: relay module, 1 channel, 5 V supply, 3.3 V logic | Must switch on with a **HIGH** signal. A LOW-triggered one stays on when the Pi is off |
| 3 diodes 1N4007 | D1, D2, D3 |
| Converter 12 V -> 5 V, 5 A, USB-C | input from 8 V or lower |
| Optocoupler module 12 V, 1 channel | or PC817 + 2.2 kOhm + 1N4148 |
| 2 inline fuse holders, fuses 5 A and 1 A | as close to the taps as possible |
| Wire 1.5 mm2 (power), 0.5 mm2 (signal, relay coils) | automotive type (FLRY) |

## Connections

1. Permanent 12 V -> 5 A fuse -> K1 pin 30. Reported colour at the radio: blue/red.
2. K1 pin 87 -> converter + input, and -> K2 COM.
3. ACC 12 V -> 1 A fuse -> D1 -> K1 pin 86. Reported colour: green/orange.
4. K2 NO -> D2 -> K1 pin 86.
5. K1 pin 85 and converter - -> body ground.
6. D3 across K1 pins 86 and 85, ring to 86.
7. ACC, after the fuse and **before D1** -> optocoupler IN+. IN- -> body ground.
8. Optocoupler OUT -> Pi pin 11 (GPIO17), GND -> Pi pin 9. Its VCC stays unconnected.
9. K2 VCC -> Pi pin 4 (5 V), IN -> pin 13 (GPIO27), GND -> pin 14.
10. Converter USB-C -> Pi.

The rings of D1 and D2 point to K1 pin 86. D1 matters most: without it K2 would feed
the ACC wire, and the Pi would never see that the key is off.

**Measure every wire before tapping it.** The colours come from forums, not from a
Mazda diagram. Permanent: 12 V with the key out. ACC: 0 V with the key out, 12 V in ACC.
Compare the terminals with the diagram printed on the relay. Disconnect the battery's
negative terminal before working on the wiring. Never put 12 V on a Pi pin.

## Test on the desk first (no 12 V)

1. Connect K2 to pins 4, 13 and 14, and a jumper between pins 9 and 11 (= key on).
2. Install the software below and reboot. The K2 light must come on during the boot.
3. Pull the jumper. The Pi shuts down, and **then the K2 light must go out**.

If the light stays on with the Pi off, do not use that module: it would drain the
battery. On the desk the Pi starts again after a while, because nothing cuts its power.

## Software

    bash setup/install_ignition.sh        # signal must read ON
    journalctl -u rx8-ignition -f         # watch it
    sudo systemctl disable --now rx8-ignition   # switch it off

Only with the car converter, add to /boot/firmware/config.txt:

    usb_max_current_enable=1

The converter cannot tell the Pi that it delivers 5 A, so the Pi would otherwise limit
its USB ports to 600 mA, and the display is powered from one of them.

## Open points

- **Cranking:** if the engine is started in the first seconds after key on, K2 is not
  closed yet and the Pi may restart once. Later K1 stays closed down to a low voltage;
  then the converter input (8 V) is the limit. Measure the voltage while cranking.
- **Parked current:** measure it. Target: practically zero, both relays are open.
- **Frozen Pi:** the hardware watchdog restarts it after 15 s.
- **Heat:** relays and converter not next to the heater box.
