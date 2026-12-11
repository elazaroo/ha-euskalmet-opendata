# Euskalmet (Open Data) Home Assistanterako

[Español](README.md) · **Euskara** · [English](README.en.md)

Home Assistanten integrazio ez-ofiziala, [Euskalmeten datu irekien APIrako](https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/): estazio meteorologikoen irakurketak 10 minuturo, herrika iragarpena eta Euskadiko abisu meteorologikoak.

> Proiektu hau ez dago Euskalmetekin ez Eusko Jaurlaritzarekin lotuta, ezta haiek babestuta ere.

## Zer eskaintzen du

Konfiguratutako estazio bakoitza gailu bat da, honekin:

| Entitatea | Deskribapena |
|---|---|
| Sentsoreak | Estazioak ematen duen neurri bakoitzeko bat: tenperatura, hezetasuna, presioa, eguzki-irradiantzia, azken 10 minutuetako prezipitazioa, haizearen abiadura, bolada eta norabidea. Haizearen desbideratzeak lehenespenez desgaituta daude. |
| Gaurko laburpena | Prezipitazio metatua, tenperatura minimoa eta maximoa eta haize-bolada maximoa gauerditik (ordu lokala), muturreko balio bakoitzaren orduarekin. |
| Kalkulatuak | Ihintz-puntua eta sentsazio termikoa, tenperatura, hezetasun eta haizetik abiatuta. |
| Azken irakurketa | Irakurketa berrienaren ordua (diagnostikoa). |
| `weather` | Uneko egoera iragarpenaren arabera, estazioak neurtutako balioak eta eguneko eta orduko iragarpena. |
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

1. HACSen, ireki ⋮ menua → **Biltegi pertsonalizatuak**.
2. Gehitu `https://github.com/elazaroo/ha-euskalmet-opendata`, **Integrazioa** motarekin.
3. Bilatu **Euskalmet (Open Data)**, deskargatu eta berrabiarazi Home Assistant.

### Eskuz

Kopiatu `custom_components/euskalmet_opendata` karpeta zure konfigurazioko `custom_components` karpetara eta berrabiarazi Home Assistant.

## Konfigurazioa

**Ezarpenak → Gailuak eta zerbitzuak → Gehitu integrazioa → Euskalmet (Open Data)**:

1. **Gakoa**: itsatsi gako pribatua. Estazio gehiago gehitzean hutsik utz dezakezu gordetakoa berrerabiltzeko.
2. **Estazioa**: estazio meteorologikoak zure Home Assistanten kokapenerainoko distantziaren arabera ordenatuta (izena, udalerria eta distantzia). Azken egunean daturik bidali duten estazioak baino ez dira onartzen.
3. **Iragarpena eta abisuak**: iragarpenaren herria eta abisu-eremua. Biak estazioaren udalerritik eta probintziatik proposatzen dira; egiaztatu itzazu.

Estazio bakoitza sarrera bereizi bat da; errepikatu prozesua beste batzuk gehitzeko.

**Aukerak** (sarreraren *Konfiguratu* botoia): eguneratze-tartea (5-60 minutu, lehenespenez 10), iragarpenaren herria eta abisu-eremua.

**Estazioz aldatzea** (sarreraren menuko *Birkonfiguratu*): beste estazio bat aukeratzen duzu eta, berriro, herria eta eremua. Entitateen identifikatzaileak, historia eta automatizazioak mantentzen dira; gailuaren izena baino ez da aldatzen.

Estazio batek 12 ordu baino gehiago irakurketarik bidali gabe badarama, abisu bat agertzen da **Ezarpenak → Konponketak** atalean, hura aldatzeko proposatuz. Datuak itzultzean bere kabuz desagertzen da.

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
- APIak 400 eskaera onartzen ditu 2 minutuko gako bakoitzeko. Estazio batek eskaera gutxi batzuk erabiltzen ditu 10 minuturo; hasierako estazio-zerrenda (150 eskaera inguru) 12 orduz gordetzen da.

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

`scripts/probe.py` scriptak APIa kontsultatzen du erantzunak egiaztatzeko (bere irteera ez da biltegira igo behar):

```bash
export EUSKALMET_TEST_LAT=43.2630 EUSKALMET_TEST_LON=-2.9350
python scripts/probe.py --sandbox --date 2022-09-26
```

*Sandbox* zerbitzariak gakorik gabe erantzuten du, baina datu zaharrekin. Ekoizpenerako, esportatu `EUSKALMET_PRIVATE_KEY` eta kendu `--sandbox`.

Akatsak eta proposamenak [issue-etan](https://github.com/elazaroo/ha-euskalmet-opendata/issues) jakinarazi.
