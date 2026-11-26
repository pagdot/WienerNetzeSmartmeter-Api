# Wiener Netze Smartmeter Integration for Home Assistant

![Tests](https://github.com/pagdot/WienerNetzeSmartmeter-Api/actions/workflows/test.yml/badge.svg)

![Hassfest](https://github.com/pagdot/WienerNetzeSmartmeter-Api/actions/workflows/hassfest.yml/badge.svg)
![Validate](https://github.com/pagdot/WienerNetzeSmartmeter-Api/actions/workflows/validate.yml/badge.svg)
![Release](https://github.com/pagdot/WienerNetzeSmartmeter-Api/actions/workflows/release.yml/badge.svg)

## About

This repo contains a custom component for [Home Assistant](https://www.home-assistant.io) that exposes a sensor
with the energy consumption and the meter reading of a registered [Wiener Netze Smartmeter](https://www.wienernetze.at/smartmeter).

The integration talks to the **official**
[Wiener Netze Smart Meter API](https://api-portal.wienerstadtwerke.at/) through the
[`wiener-netze-smart-meter-api`](https://pypi.org/project/wiener-netze-smart-meter-api/)
python package. To do so it does require you to order access to the API (see below).

## FAQs

TODO

## Installation

### Manual

Copy `<project-dir>/custom_components/wnsmapi` into `<home-assistant-root>/config/custom_components`

### HACS

TODO

<!--
1. Search for `Wiener Netze Smart Meter` or `wnsmapi` in HACS
2. Install
3. ...
4. Profit!

The integration depends on the python package `wiener-netze-smart-meter-api`, which Home
Assistant installs automatically for custom components.
-->

## Getting the API credentials

The API is not enabled by default, you have to order access to it first:

1. Create an account at the [Developer Portal of the Wiener Stadtwerke](https://api-portal.wienerstadtwerke.at/)
2. Create an application here for the `WN_SMART_METER_API`
3. When the application is approved you will get an e-mail from API Developer Portal. The API-key is then found in the details of the newly created application.
4. Write an e-mail to the [Smart Meter Portal Support](mailto:support.sm-portal@wienit.at?subject=Anfrage%20zur%20%C3%9Cberpr%C3%BCfung%20und%20Fertigstellung%20der%20Anmeldung%20zur%20Smart%20Meter-Public%20API&body=Sehr%20geehrtes%20Support-Team%2C%0A%0AIch%20bitte%20um%20%C3%9Cberpr%C3%BCfung%20und%20Fertigstellung%20der%20Anmeldung%20zur%20Smart%20Meter-Public%20API%0A%0AApplikationsname%20(aus%20dem%20WSTW%20Developer-Portal)%3A%20%5B%5BName%20der%20App%20im%20Developer%20Portal%5D%5D%0ASmart%20Meter-Portal%20E-Mail-Adresse%3A%20%5B%5BE-Mail%20Adresse%20vom%20WienerNetze%2FlogWien%20Account%20in%20dem%20das%20Smartmeter%20registriert%20ist%5D%5D%0A%0AMit%20freundlichen%20Gr%C3%BC%C3%9Fen%0A%0A%5B%5BDein%20Name%5D%5D) to connect the application with the Smart Meter Portal user. It usually takes a few weeks to get a response. Include *name of the application created in the developer portal*
Afterwards the client-ID and client-secret can be found in the settings of the Smart Meter-Businessportal.

Keep the three values (`client_id`, `client_secret`, `api_key`) at hand for the configuration
below — and treat them as secrets.

## Configure

You can choose between UI configuration or manual configuration
(by adding your credentials to `configuration.yaml` and `secrets.yaml` resp.).
After successful configuration you can add the sensors to your favourite dashboard,
or even to your energy dashboard to track your total consumption.

### UI

<img src="./doc/wnsmapi1.png" alt="Settings" width="500"/>
<img src="./doc/wnsmapi2.png" alt="Integrations" width="500"/>
<img src="./doc/wnsmapi3.png" alt="Add Integration" width="500"/>
<img src="./doc/wnsmapi4.png" alt="Search for WienerNetze" width="500"/>
<img src="./doc/wnsmapi5.png" alt="Authenticate with your credentials" width="500"/>
<img src="./doc/wnsmapi6.png" alt="Observe that all your smartmeters got imported" width="500"/>

The configuration dialog asks for the client ID, the client secret and the API key
described above; the optional fields (retries, timeouts, chunk size, fetch interval)
have sensible defaults and may be left out.

### Options

After setup you can change the **fetch interval** (how often the sensor state and
the energy dashboard are updated, in hours, default `3`) at any time from
*Settings → Devices & Services → Wiener Netze Smartmeter → Options* without
re-entering the credentials.

### Manual

See [Example configuration files](https://github.com/pagdot/WienerNetzeSmartmeter-Api/blob/main/example/configuration.yaml)

```yaml
sensor:
  - platform: wnsmapi
    client_id: !secret wnsmapi_client_id
    client_secret: !secret wnsmapi_client_secret
    api_key: !secret wnsmapi_api_key
    # optional, defaults to all zaehlpunkte of your profile
    zaehlpunkte:
      - AT00001234567890000000G0000000
    # optional, hours between fetching new data (default: 3)
    fetch_interval: 3
```
