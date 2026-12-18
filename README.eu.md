<p align="center">
  <img src="https://raw.githubusercontent.com/elazaroo/ha-euskalmet-opendata/main/custom_components/euskalmet_opendata/brand/icon@2x.png" alt="" width="112">
</p>

<h1 align="center">Euskalmet (Open Data)</h1>

<p align="center">
  Euskadiko estazioen irakurketak, iragarpena, abisuak eta radarra,<br>
  <a href="https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/">Euskalmeten datu irekien APItik</a>.
</p>

<p align="center">
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/releases/latest"><img src="https://img.shields.io/github/v/release/elazaroo/ha-euskalmet-opendata?style=flat-square" alt="Release"></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=flat-square" alt="HACS"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white" alt="Home Assistant 2026.10+">
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/elazaroo/ha-euskalmet-opendata/validate.yml?branch=main&style=flat-square&label=validate" alt="Validate"></a>
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/elazaroo/ha-euskalmet-opendata/tests.yml?branch=main&style=flat-square&label=tests" alt="Tests"></a>
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/LICENSE"><img src="https://img.shields.io/github/license/elazaroo/ha-euskalmet-opendata?style=flat-square" alt="License"></a>
</p>

<p align="center"><a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/README.md">English</a> · <a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/README.es.md">Español</a> · <b>Euskara</b></p>

> Proiektu hau ez dago Euskalmetekin ez Eusko Jaurlaritzarekin lotuta, ezta haiek babestuta ere.

## Nabarmenenak

- **Estazioaren irakurketak 10 minuturo**, eta balio zahar bat *ez erabilgarri* gisa agertzen da, inoiz ez 0 gisa.
- **Gaurko laburpena**: prezipitazio metatua, minimoa, maximoa eta haize-bolada handiena gauerditik, irakurketekin kalkulatuta, eskaera gehigarririk gabe.
- **Eguneko eta orduko iragarpena** eta zure eremuko **abisu meteorologikoak**.
- **Prezipitazio-radarra**, begiratzen duzun bitartean bakarrik deskargatzen dena.
- Aukerako **kostaldeko** (olatuak, itsasoaren tenperatura, mareak) eta **polen** sentsoreak.
- **Arina**: ez da ezer instalatu behar, eta 12 eskaera inguru egiten ditu orduko estazio bakoitzeko.
- **Ingelesez, gaztelaniaz eta euskaraz**.

<p align="center">
  <img src="https://raw.githubusercontent.com/elazaroo/ha-euskalmet-opendata/main/docs/images/radar.png" alt="Euskalmeten prezipitazio-radarraren kamera" width="480"><br>
  <sub>Prezipitazio-radarraren kamera. Datuak: Euskalmet (CC BY 4.0); oinarrizko mapa: Natural Earth.</sub>
</p>

## Zer eskaintzen du

Konfiguratutako estazio bakoitza gailu bat da, honekin:

| Entitatea | Deskribapena |
|---|---|
| Sentsoreak | Estazioak ematen duen neurri bakoitzeko bat: tenperatura, hezetasuna, presioa, eguzki-irradiantzia, azken 10 minutuetako prezipitazioa, haizearen abiadura, bolada eta norabidea. Haizearen desbideratzeak lehenespenez desgaituta daude. |
| Gaurko laburpena | Prezipitazio metatua, tenperatura minimoa eta maximoa eta haize-bolada maximoa gauerditik (ordu lokala), muturreko balio bakoitzaren orduarekin. |
| Kalkulatuak | Ihintz-puntua eta sentsazio termikoa, tenperatura, hezetasun eta haizetik abiatuta. |
| Azken irakurketa | Irakurketa berrienaren ordua (diagnostikoa). |
| `weather` | Uneko egoera iragarpenaren arabera, estazioak neurtutako euriarekin eta eguzki-argiarekin zuzenduta; estazioak neurtutako balioak eta eguneko eta orduko iragarpena. |
| Abisu meteorologikoa | Sentsore bitarra, piztuta gaur aukeratutako eremuan abisu horia, laranja edo gorria dagoen bitartean. |
| Abisu-maila | Gaurko eta biharko maila: `none`, `yellow`, `orange` edo `red`. |
| Kostaldea | Olatuen altuera eta itsasoaren tenperatura (itsas iragarpenaren testuarekin eta ikusgarritasunarekin), eta mareen taula duen portu hurbilenaren hurrengo itsasgora eta itsasbehera, beren altuerarekin. Lehenespenez iragarpenaren herria kostaldekoa denean bakarrik daude gaituta; bestela, zuk gai ditzakezu. Desgaituta daudenean ez dute eskaerarik egiten. |
| Polena | Lehenespenez desgaituta. Polen-aleak m³ bakoitzeko, hurbilen dagoen polen-hartzailean (Bilbo, Vitoria-Gasteiz edo Donostia) argitaratutako azken egunean, datarekin eta espezie bakoitzaren zenbaketarekin. Desgaituta dagoenean ez du eskaerarik egiten. |
| Prezipitazio-radarra | Euskalmeten radarraren azken irudia mapa baten gainean erakusten duen kamera (10 minuturo, Kapilduiren inguruko 100 km). Norbaitek begiratzen duenean bakarrik deskargatzen da. |

Entitate guztiek dakarte atribuzio hau: *Datos: Euskalmet - Agencia Vasca de Meteorología (CC BY 4.0)*.

## Betekizunak

- Home Assistant 2026.10 edo berriagoa.
- Euskalmeten APIaren gako bat (doakoa).

## Gakoa lortzea

1. Ireki [Euskalmeten APIaren orria](https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/) Open Data Euskadin, eta sartu bertan estekatutako gakoak eskatzeko atarian (`api.euskadi.eus/met01uiApiKeyUsersWar`).
2. Erregistratu eta eskatu sarbidea. Gako pare bat jasoko duzu: integrazioak **gako pribatua** baino ez du behar.
3. Gorde leku seguru batean. `BEGIN`/`END` lerroekin edo gabe itsats dezakezu, baita lerro-jauziak galduta ere.

Home Assistantek bere konfigurazioan gordetzen du gakoa, eta integrazioak ez du inoiz erregistroetan edo diagnostikoetan idazten.

## Instalazioa

### HACS bidez

[![Ireki biltegi hau HACSen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=elazaroo&repository=ha-euskalmet-opendata&category=integration)

1. HACSen, ireki ⋮ menua → **Biltegi pertsonalizatuak**.
2. Gehitu `https://github.com/elazaroo/ha-euskalmet-opendata`, **Integrazioa** motarekin.
3. Bilatu **Euskalmet (Open Data)**, deskargatu eta berrabiarazi Home Assistant.

### Eskuz

Kopiatu `custom_components/euskalmet_opendata` karpeta zure konfigurazioko `custom_components` karpetara eta berrabiarazi Home Assistant.

## Konfigurazioa

[![Gehitu Euskalmet (Open Data) integrazioa](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=euskalmet_opendata)

**Ezarpenak → Gailuak eta zerbitzuak → Gehitu integrazioa → Euskalmet (Open Data)**:

1. **Gakoa**: itsatsi gako pribatua. Estazio gehiago gehitzean hutsik utz dezakezu gordetakoa berrerabiltzeko.
2. **Estazioa**: estazio meteorologikoak zure Home Assistanten kokapenerainoko distantziaren arabera ordenatuta (izena, udalerria eta distantzia). Azken egunean daturik bidali duten estazioak baino ez dira onartzen.
3. **Iragarpena eta abisuak**: iragarpenaren herria eta abisu-eremua. Biak estazioaren udalerritik eta probintziatik proposatzen dira; egiaztatu itzazu.

Estazio bakoitza sarrera bereizi bat da; errepikatu prozesua beste batzuk gehitzeko.

**Aukerak** (sarreraren *Konfiguratu* botoia): eguneratze-tartea (5-60 minutu, lehenespenez 10), iragarpenaren herria eta abisu-eremua.

**Estazioz aldatzea** (sarreraren menuko *Birkonfiguratu*): beste estazio bat aukeratzen duzu eta, berriro, herria eta eremua. Entitateen identifikatzaileak, historia eta automatizazioak mantentzen dira; gailuaren izena baino ez da aldatzen.

Estazio batek 12 ordu baino gehiago irakurketarik bidali gabe badaramatza, abisu bat agertzen da **Ezarpenak → Konponketak** atalean, hura aldatzeko proposatuz. Datuak itzultzean bere kabuz desagertzen da.

Euskalmetek gakoa baztertzen badu, Home Assistantek berri bat eskatuko du eta aurrekoa erabiltzen zuten estazio guztiei aplikatuko die.

## Entitateak

Identifikatzaileak Home Assistanten hizkuntzaren araberakoak dira. *Zorrotza* estaziorako, euskaraz:

- `sensor.zorrotza_tenperatura`, `sensor.zorrotza_hezetasuna`, `sensor.zorrotza_presioa`, `sensor.zorrotza_haizearen_abiadura`…
- `weather.zorrotza`
- `binary_sensor.zorrotza_abisu_meteorologikoa`
- `camera.zorrotza_prezipitazio_radarra`

90 minutu baino zaharragoa den balio bat, edo estazioak bidaltzeari uzten dion neurri bat, **ez erabilgarri** gisa erakusten da, inoiz ez 0 gisa.

### Abisu meteorologikoaren atributuak

| Atributua | Edukia |
|---|---|
| `zone` | Abisu-eremua, adib. `bizkaia_coast` |
| `level` | `green`, `yellow`, `orange` edo `red` |
| `causes` | Euskalmeten arrazoi-kodeak, adib. `SEA_COAST_RISK_GALE` |
| `description` | Abisuaren testua, euskaraz Home Assistant euskaraz badago, eta gaztelaniaz gainerakoetan |
| `valid_from`, `valid_until` | Abisuari dagokion eguna (ordu zehatzak, badaude, testuan datoz) |
| `issued` | Argitaratze-ordua |
| `upcoming` | Hurrengo egunetarako argitaratutako abisuak |

## Adibideak

### Iragarpen-txartela

```yaml
type: weather-forecast
entity: weather.zorrotza
forecast_type: hourly
```

### Radarra

```yaml
type: picture-entity
entity: camera.zorrotza_prezipitazio_radarra
show_state: false
```

`time` atributuak irudiak erakusten dituen 10 minutuen hasiera adierazten du.

### Abisua dagoenean bakarrik ikusten den txartela

```yaml
type: conditional
conditions:
  - condition: state
    entity: binary_sensor.zorrotza_abisu_meteorologikoa
    state: "on"
card:
  type: markdown
  content: >-
    **Abisua: {{ state_attr('binary_sensor.zorrotza_abisu_meteorologikoa', 'level') }}**

    {{ state_attr('binary_sensor.zorrotza_abisu_meteorologikoa', 'description') }}
```

### Jakinarazpena abisu bat aktibatzean

```yaml
alias: Euskalmeten abisua
triggers:
  - trigger: state
    entity_id: binary_sensor.zorrotza_abisu_meteorologikoa
    to: "on"
actions:
  - action: notify.notify
    data:
      title: "Abisua: {{ state_attr(trigger.entity_id, 'level') }}"
      message: "{{ state_attr(trigger.entity_id, 'description') }}"
```

## Mugak

- Euskalmetek 10-15 minutu inguruko atzerapenarekin argitaratzen ditu irakurketak.
- Gaurko laburpena estazioaren irakurketekin kalkulatzen da: estazioak denbora batez daturik bidaltzen ez badu, metatua laburra gera daiteke.
- Zerrendako estazio batzuek ez dute daturik bidaltzen edo ez dituzte magnitude guztiak neurtzen.
- Euskalmetek ez du ikur meteorologikoen taula osorik argitaratzen: ezagunak zuzenean itzultzen dira eta gainerakoak deskribapenetik. Baliokide argirik gabeko ikur batek egoera ezezagun uzten du.
- Abisuen testuak gaztelaniaz eta euskaraz baino ez daude.
- Itsas iragarpena bakarra da euskal kostalde osorako, eta Euskalmetek Bilboko eta Pasaiako mareen taulak baino ez ditu argitaratzen.
- Osasun Sailak astean behin eta astebete baino gehiagoko atzerapenarekin argitaratzen ditu polen-zenbaketak: sentsoreak eskuragarri dagoen azken eguna erakusten du, ez gaurkoa. Begiratu beti `date` atributua.
- Euskalmetek radarraren irudi bakoitza 20 minutu inguruko atzerapenarekin argitaratzen du.
- APIak 400 eskaera onartzen ditu gako bakoitzeko 2 minutuan, eguneko mugarik gabe. Estazio batek 12 eskaera inguru egiten ditu orduko: irakurketak 10 minuturo (konfiguragarria), iragarpena orduro, abisuak 30 minuturo eta, gaituta badaude, kostaldea 3 orduro eta polena 6 orduro. Hasierako estazio-zerrenda (150 eskaera inguru) 12 orduz gordetzen da.

## Lizentzia eta datuak

- Kodea: [MIT](LICENSE).
- Datuak: Euskalmet - Meteorologiako Euskal Agentzia, Open Data Euskadiren bidez, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.eu) lizentziarekin. Berrerabiltzen badituzu, aipatu iturria.
- Polena: Eusko Jaurlaritzako Osasun Saila, Open Data Euskadiren bidez.
- Radarraren oinarrizko mapa: [Natural Earth](https://www.naturalearthdata.com/) (jabari publikoa).

## Garapena

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pre-commit install
pytest
```

Akatsak eta proposamenak [issue-etan](https://github.com/elazaroo/ha-euskalmet-opendata/issues) jakinarazi.
