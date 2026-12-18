<p align="center">
  <img src="https://raw.githubusercontent.com/elazaroo/ha-euskalmet-opendata/main/custom_components/euskalmet_opendata/brand/icon@2x.png" alt="" width="112">
</p>

<h1 align="center">Euskalmet (Open Data)</h1>

<p align="center">
  Lecturas de las estaciones, previsión, avisos y radar de Euskadi,<br>
  desde la <a href="https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/">API de datos abiertos de Euskalmet</a>.
</p>

<p align="center">
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/releases/latest"><img src="https://img.shields.io/github/v/release/elazaroo/ha-euskalmet-opendata?style=flat-square" alt="Release"></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=flat-square" alt="HACS"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white" alt="Home Assistant 2026.10+">
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/elazaroo/ha-euskalmet-opendata/validate.yml?branch=main&style=flat-square&label=validate" alt="Validate"></a>
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/elazaroo/ha-euskalmet-opendata/tests.yml?branch=main&style=flat-square&label=tests" alt="Tests"></a>
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/LICENSE"><img src="https://img.shields.io/github/license/elazaroo/ha-euskalmet-opendata?style=flat-square" alt="License"></a>
</p>

<p align="center"><a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/README.md">English</a> · <b>Español</b> · <a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/README.eu.md">Euskara</a></p>

> Este proyecto no está afiliado, respaldado ni vinculado a Euskalmet ni al Gobierno Vasco.

## Lo más destacado

- **Lecturas de la estación cada 10 minutos**, y un valor antiguo aparece como *no disponible*, nunca como 0.
- **Resumen de hoy**: lluvia acumulada, mínima, máxima y racha más fuerte desde medianoche, calculados con las lecturas sin peticiones extra.
- **Previsión diaria y por horas** y **avisos meteorológicos** de tu zona.
- **Radar de precipitación** que solo se descarga mientras lo miras.
- Sensores opcionales de **costa** (olas, temperatura del mar, mareas) y **polen**.
- **Ligera**: nada que instalar y unas 12 peticiones por hora por estación.
- En **inglés, castellano y euskera**.

<p align="center">
  <img src="https://raw.githubusercontent.com/elazaroo/ha-euskalmet-opendata/main/docs/images/radar.png" alt="Cámara del radar de precipitación de Euskalmet" width="480"><br>
  <sub>La cámara del radar de precipitación. Datos: Euskalmet (CC BY 4.0); mapa base: Natural Earth.</sub>
</p>

## Qué ofrece

Cada estación configurada aparece como un dispositivo con:

| Entidad | Descripción |
|---|---|
| Sensores | Una por cada medida que da la estación: temperatura, humedad, presión, irradiancia solar, precipitación de los últimos 10 minutos, velocidad, racha y dirección del viento. Las desviaciones del viento están desactivadas por defecto. |
| Resumen de hoy | Precipitación acumulada, temperatura mínima y máxima y racha máxima desde la medianoche (hora local), con la hora de cada extremo. |
| Calculados | Punto de rocío y sensación térmica, a partir de temperatura, humedad y viento. |
| Última lectura | Hora de la lectura más reciente (diagnóstico). |
| `weather` | Estado actual según la previsión, corregido con la lluvia y la luz solar que mide la estación; valores medidos por la estación y previsión diaria y por horas. |
| Aviso meteorológico | Sensor binario encendido mientras hay aviso amarillo, naranja o rojo hoy en la zona elegida. |
| Nivel de aviso | Nivel de hoy y de mañana: `none`, `yellow`, `orange` o `red`. |
| Costa | Altura de las olas y temperatura del mar (con el texto de la previsión marítima y la visibilidad), y próxima pleamar y bajamar del puerto más cercano con tabla de mareas, con su altura. Activadas por defecto solo si la localidad de previsión es costera; si no, puedes activarlas tú. Desactivadas no hacen ninguna petición. |
| Polen | Desactivado por defecto. Granos de polen por m³ del último día publicado en el captador más cercano (Bilbao, Vitoria-Gasteiz o Donostia), con la fecha y el recuento por especie. Desactivado no hace ninguna petición. |
| Radar de precipitación | Cámara con la última imagen del radar de Euskalmet (cada 10 minutos, 100 km alrededor de Kapildui) sobre un mapa. Solo se descarga cuando alguien la mira. |

Todas las entidades llevan la atribución *Datos: Euskalmet - Agencia Vasca de Meteorología (CC BY 4.0)*.

## Requisitos

- Home Assistant 2026.10 o posterior.
- Una clave de la API de Euskalmet (gratuita).

## Conseguir la clave

1. Abre la [página de la API de Euskalmet](https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/) en Open Data Euskadi y entra en el portal de solicitud de claves que enlaza (`api.euskadi.eus/met01uiApiKeyUsersWar`).
2. Regístrate y solicita el acceso. Recibirás una pareja de claves: la integración solo necesita la **clave privada**.
3. Guárdala en un lugar seguro. Puedes pegarla con o sin las líneas `BEGIN`/`END`, y aunque se pierdan los saltos de línea.

Home Assistant guarda la clave en su configuración y la integración nunca la escribe en los registros ni en los diagnósticos.

## Instalación

### Con HACS

[![Abrir este repositorio en HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=elazaroo&repository=ha-euskalmet-opendata&category=integration)

1. En HACS, abre el menú ⋮ → **Repositorios personalizados**.
2. Añade `https://github.com/elazaroo/ha-euskalmet-opendata` con el tipo **Integración**.
3. Busca **Euskalmet (Open Data)**, descárgala y reinicia Home Assistant.

### Manual

Copia la carpeta `custom_components/euskalmet_opendata` en la carpeta `custom_components` de tu configuración y reinicia Home Assistant.

## Configuración

[![Añadir la integración Euskalmet (Open Data)](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=euskalmet_opendata)

**Ajustes → Dispositivos y servicios → Añadir integración → Euskalmet (Open Data)**:

1. **Clave**: pega la clave privada. Al añadir más estaciones puedes dejarla vacía para reutilizar la ya guardada.
2. **Estación**: las estaciones meteorológicas aparecen ordenadas por distancia a la ubicación de tu Home Assistant (nombre, municipio y distancia). Solo se aceptan estaciones con datos en el último día.
3. **Previsión y avisos**: localidad de previsión y zona de avisos. Ambas se proponen a partir del municipio y la provincia de la estación; compruébalas.

Cada estación es una entrada independiente; repite el proceso para añadir otras.

**Opciones** (botón *Configurar* de la entrada): intervalo de actualización (5-60 minutos, 10 por defecto), localidad de previsión y zona de avisos.

**Cambiar de estación** (*Reconfigurar* en el menú de la entrada): eliges otra estación y, de nuevo, localidad y zona. Se conservan los identificadores de las entidades, el historial y las automatizaciones; solo cambia el nombre del dispositivo.

Si una estación pasa más de 12 horas sin enviar lecturas, aparece un aviso en **Ajustes → Reparaciones** que propone cambiarla. Desaparece solo cuando vuelven los datos.

Si Euskalmet rechaza la clave, Home Assistant pedirá una nueva y la aplicará a todas las estaciones que usaban la anterior.

## Entidades

Los identificadores dependen del idioma de Home Assistant. Para la estación *Zorrotza* en español:

- `sensor.zorrotza_temperatura`, `sensor.zorrotza_humedad`, `sensor.zorrotza_presion`, `sensor.zorrotza_velocidad_del_viento`…
- `weather.zorrotza`
- `binary_sensor.zorrotza_aviso_meteorologico`
- `camera.zorrotza_radar_de_precipitacion`

Un valor con más de 90 minutos o una medida que la estación deja de enviar se muestran como **no disponibles**, nunca como 0.

### Atributos del aviso meteorológico

| Atributo | Contenido |
|---|---|
| `zone` | Zona de avisos, p. ej. `bizkaia_coast` |
| `level` | `green`, `yellow`, `orange` o `red` |
| `causes` | Códigos de causa de Euskalmet, p. ej. `SEA_COAST_RISK_GALE` |
| `description` | Texto del aviso, en euskera si Home Assistant está en euskera y en castellano en los demás casos |
| `valid_from`, `valid_until` | Día al que se aplica el aviso (las horas concretas, si las hay, vienen en el texto) |
| `issued` | Hora de emisión |
| `upcoming` | Avisos ya emitidos para los próximos días |

## Ejemplos

### Tarjeta de previsión

```yaml
type: weather-forecast
entity: weather.zorrotza
forecast_type: hourly
```

### Radar

```yaml
type: picture-entity
entity: camera.zorrotza_radar_de_precipitacion
show_state: false
```

El atributo `time` indica el inicio de los 10 minutos que muestra la imagen.

### Tarjeta visible solo con aviso

```yaml
type: conditional
conditions:
  - condition: state
    entity: binary_sensor.zorrotza_aviso_meteorologico
    state: "on"
card:
  type: markdown
  content: >-
    **Aviso {{ state_attr('binary_sensor.zorrotza_aviso_meteorologico', 'level') }}**

    {{ state_attr('binary_sensor.zorrotza_aviso_meteorologico', 'description') }}
```

### Notificación si mañana hay aviso naranja o rojo

```yaml
alias: Aviso de Euskalmet para mañana
triggers:
  - trigger: state
    entity_id: sensor.zorrotza_nivel_de_aviso_manana
    to:
      - orange
      - red
actions:
  - action: notify.notify
    data:
      message: "Mañana hay aviso {{ states('sensor.zorrotza_nivel_de_aviso_manana') }}"
```

### Notificación al activarse un aviso

```yaml
alias: Aviso de Euskalmet
triggers:
  - trigger: state
    entity_id: binary_sensor.zorrotza_aviso_meteorologico
    to: "on"
actions:
  - action: notify.notify
    data:
      title: "Aviso {{ state_attr(trigger.entity_id, 'level') }}"
      message: "{{ state_attr(trigger.entity_id, 'description') }}"
```

## Limitaciones

- Euskalmet publica las lecturas con unos 10-15 minutos de retraso.
- El resumen de hoy se calcula con las lecturas de la estación: si esta deja de enviar datos durante un rato, el acumulado puede quedarse corto.
- Algunas estaciones del listado no envían datos o no miden todas las magnitudes.
- Euskalmet no publica una tabla completa de símbolos meteorológicos: los conocidos se traducen directamente y el resto a partir de su descripción. Un símbolo sin equivalencia clara deja el estado como desconocido.
- Los textos de los avisos solo existen en castellano y euskera.
- La previsión marítima es única para toda la costa vasca y Euskalmet solo publica tablas de mareas de Bilbao y Pasaia.
- El Departamento de Salud publica los recuentos de polen una vez a la semana y con más de una semana de retraso: el sensor muestra el último día disponible, no el de hoy. Consulta siempre el atributo `date`.
- Euskalmet publica cada imagen del radar con unos 20 minutos de retraso.
- La API limita a 400 peticiones cada 2 minutos por clave, sin límite diario. Una estación hace unas 12 peticiones por hora: lecturas cada 10 minutos (configurable), previsión cada hora, avisos cada 30 minutos y, si están activados, costa cada 3 horas y polen cada 6 horas. La lista inicial de estaciones (unas 150 peticiones) se guarda 12 horas.

## Licencia y datos

- Código: [MIT](LICENSE).
- Datos: Euskalmet - Agencia Vasca de Meteorología, a través de Open Data Euskadi, con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). Si los reutilizas, cita la fuente.
- Polen: Departamento de Salud del Gobierno Vasco, a través de Open Data Euskadi.
- Mapa base del radar: [Natural Earth](https://www.naturalearthdata.com/) (dominio público).

## Desarrollo

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pre-commit install
pytest
```

Los errores y propuestas van en [issues](https://github.com/elazaroo/ha-euskalmet-opendata/issues).
