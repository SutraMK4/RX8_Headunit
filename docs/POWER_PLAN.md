# Power in the car: on with the key, clean shutdown without it

Status: designed, software tested with a simulated signal. Not yet wired in the car.

![Wiring](power_wiring.svg)

## How it works

| Time | What happens |
|---|---|
| Key on | The delay relay switches 12 V through at once, the Pi boots |
| Key off, 0 s | The relay keeps the power on. The Pi sees the signal disappear |
| 10 s | Still off: the Pi shuts down (engine cranking is shorter than 10 s) |
| ~25 s | The Pi is off, the card is safe |
| 60 s | The relay cuts the power. Only the relay itself still draws current |

Key back on between 10 and 60 s: the power never went away, so a wake alarm
starts the Pi again about 85 s after key-off.

## Parts

| Part | Notes |
|---|---|
| 12 V delay-off relay, 60 s, with socket | e.g. MRS 1.022.113.03 (0.5-60 s, 15 A), set to 60 s. "Abfallverzögert", not "anzugsverzögert" |
| Converter 12 V -> 5 V, 5 A, USB-C | input from 8 V or lower |
| Optocoupler PC817 + resistor 2.2 kOhm + diode 1N4148 | or a ready-made 12 V -> 3.3 V optocoupler module, 1 channel |
| 2 inline fuse holders, fuses 5 A and 1 A | as close to the taps as possible |
| Wire 1.5 mm2 (power), 0.5 mm2 (signal) | automotive type (FLRY) |

## Connections

1. Permanent 12 V -> 5 A fuse -> relay 30. Reported colour at the radio: blue/red.
2. Accessory 12 V (ACC) -> 1 A fuse -> relay 15 and the optocoupler input. Reported: green/orange.
3. Relay 87 -> converter + input. Relay 31, converter - -> body ground.
4. Converter USB-C -> Pi.
5. Optocoupler input: ACC -> 2.2 kOhm -> PC817 pin 1, pin 2 -> body ground.
   Diode 1N4148 across it, cathode (ring) to pin 1.
6. Optocoupler output: PC817 pin 4 -> Pi pin 11 (GPIO17), pin 3 -> Pi pin 9 (GND).

**Measure every wire before tapping it.** The colours come from forums, not from a
Mazda diagram. Permanent: 12 V with the key out. ACC: 0 V with the key out, 12 V in ACC.
Compare the terminals with the diagram printed on the relay. Disconnect the battery's
negative terminal before working on the wiring. Never put 12 V on a Pi pin.

## Software

    bash setup/install_ignition.sh        # signal must read ON
    journalctl -u rx8-ignition -f         # watch it
    sudo systemctl disable --now rx8-ignition   # switch it off

Only with the car converter, add to /boot/firmware/config.txt:

    usb_max_current_enable=1

The converter cannot tell the Pi that it delivers 5 A, so the Pi would otherwise limit
its USB ports to 600 mA, and the display is powered from one of them.

## Open points

- **Cranking:** the MRS relay is specified from 10 V. A cold start can pull the battery
  lower for a moment, and the relay may then drop out. Test it; if the Pi restarts while
  cranking, choose a relay or converter setup that holds at 6-7 V.
- **Parked current:** measure it. Target: below 5 mA.
- **Heat:** relay and converter not next to the heater box.
