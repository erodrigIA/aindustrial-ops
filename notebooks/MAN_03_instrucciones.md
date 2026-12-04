# Man 03 · MQTT a mano (VS Code, ~1 h, sin modelos)

**Para qué:** usar MQTT vos mismo con `paho-mqtt` contra tu Mosquitto y entender las decisiones del proyecto: qué va retenido, por qué QoS 1, cómo funciona el Last Will y cuánto cuesta por el LTE del KNOT.

## 1. Preparar (5 min)

1. Copiá `man_03_mqtt.ipynb` a `C:\aindustrial-ops\notebooks\` y elegí el kernel del `.venv` (como siempre).
2. Mosquitto tiene que estar corriendo. En PowerShell:
   ```powershell
   Get-Service mosquitto
   ```
   Si no dice `Running`, en PowerShell **como administrador**: `Start-Service mosquitto`.
3. `paho-mqtt` ya está en el venv (lo usa la API desde F3). Si no: `.\.venv\Scripts\python -m pip install "paho-mqtt>=2"`.
4. **Opcional, para ver tráfico real en la parte 1:** prendé la API (latido del nodo cada 5 s) y dejá el KNOT conectado. Si inspeccionás una foto desde QEdge mientras escucha, ves pasar el evento de la pieza.
5. Opcional, para mirar en paralelo desde otra terminal:
   ```powershell
   & "C:\Program Files\mosquitto\mosquitto_sub.exe" -t "man03/#" -v
   ```

**No toca producción:** solo **lee** `planta/#`. Todo lo que publica va a `man03/...` y la celda de limpieza borra los retenidos al final. No le manda nada al KNOT.

## 2. Partes

| Parte | Qué hacés | Resultado esperado |
|---|---|---|
| 0 | Conectar | `conectado: True` |
| 1 | `on_message` propio, escuchar `planta/#`, decidir online / no_responde / caído | ves los retenidos (R) del KNOT y del nodo |
| 2 | Wildcards `+` y `#` a mano | 9/9 contra paho |
| 3 | Retenido vs no retenido con un cliente que llega tarde; borrar un retenido | solo llega la config |
| 4 | QoS 0 vs 1 con sesión persistente (predecís antes) | QoS 0 = 0, QoS 1 = 5 |
| 5 | Last Will: apagado limpio, proceso matado, cable cortado | None / ~0 s / ~8–12 s |
| 6 | `msg_id` del contrato (vectores de prueba) y presupuesto del LTE | 3 ✓; ~25 MB/mes por eventos |
| 7 | Explicación para entrevista | texto propio |

## 3. Si algo falla

- **`ConnectionRefusedError`**: Mosquitto parado → `Start-Service mosquitto` (como admin).
- **La parte 1 no muestra nada**: tu broker no tiene retenidos y no hay nadie publicando. Prendé la API o el KNOT y repetí. Igual podés seguir: las demás partes publican sus propios mensajes.
- **`fromisoformat` no entiende la `Z`**: necesitás Python 3.11 o más nuevo (`python --version` en el venv).
- **La parte 5 C tarda más de 15 s y da `None`**: Mosquitto revisa los keepalive cada tanto; subí `espera_max` a 25.

## 4. Al terminar

Pasame la salida de la parte 5 (los 3 tiempos) y el resultado del ejercicio 8. Con eso cerramos el man 03.
