<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Pregunta a tu casa por tus correos
</h1>

<p align="center"><b>Responde en voz alta, y tus dispositivos actúan cuando un correo lo dice.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Pruebas"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Versión"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 o posterior">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0E6F78" alt="Licencia MIT"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · Español · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

**Vigimail es una integración de [Home Assistant](https://www.home-assistant.io) que lee tu buzón con la IA que elijas:** Google Gemini, OpenAI, Claude o una local con Ollama. Funciona con Gmail, iCloud, Yahoo, Proton Mail y la mayoría de los buzones con IMAP. Todo está en una página del menú, sin YAML.

<div align="center">

![Una pregunta sobre un paquete recibe su respuesta. Después basta una frase para que el altavoz de la cocina anuncie los paquetes entregados](docs/images/ask.gif)

</div>

## Llega un correo, tu casa actúa

| El correo | Tu casa |
| --- | --- |
| 📦 Tu paquete ha sido entregado | lo dice en la cocina |
| 🏬 Tu paquete te espera en el punto de recogida | te lo recuerda cuando abres la puerta de casa |
| 🎥 Tu videollamada es a las 14:00 | pone la lámpara del despacho en rojo y pausa el robot aspirador hasta que termine la llamada |
| 🏫 Un mensaje del colegio, de tu jefe o de un cliente | enciende la lámpara de alerta hasta que lo hayas leído |
| 🧾 Tu factura de internet, más alta que el mes pasado | pone la lámpara de alerta en rojo hasta que la hayas visto |
| 📷 Tu cámara está sin conexión | reinicia su enchufe inteligente |

Basta una frase: *Durante mis videollamadas, pon la lámpara del despacho en rojo.* Vigimail encuentra esos correos, muestra lo que ha entendido y crea una automatización normal que puedes abrir y cambiar. Maneja tus luces, enchufes, altavoces, calefacción, persianas, robots, escenas y scripts.

## Preguntar, o solo escuchar

*¿Cuándo llega mi paquete? ¿Qué me queda por pagar? ¿A qué hora sale mi tren el lunes?* Pregunta en la página, o en voz alta con el [asistente de voz](https://www.home-assistant.io/voice_control/) de tu casa. Si tus correos no lo dicen, Vigimail te lo dice.

Cada mañana, un altavoz también puede resumir tu día: entregas, citas, facturas, quién espera una respuesta. Se calla cuando nada importa.

![La página de Vigimail: la respuesta a una pregunta, las noticias del día, lo que te espera y lo que viene](docs/images/page.png)

## Qué lo hace diferente

- **Gemini, ChatGPT y los demás** responden en una pantalla, cuando preguntas. Vigimail habla en la habitación y actúa en tu casa.
- **La [integración IMAP](https://www.home-assistant.io/integrations/imap)** te da el texto en bruto, y tú escribes una plantilla para cada remitente. Aquí, una frase vale para todos.
- **[Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages)** sigue los paquetes de los transportistas que conoce. Vigimail lee a cualquier remitente, para lo que sea. Se llevan bien.

<!-- ha-marketplace:exclude-start -->
## Instalar

Necesitas Home Assistant 2026.8 o posterior.

[![Abrir Vigimail en el Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Pulsa el botón de arriba, o abre el Marketplace, elige **Añadir desde enlace** y pega `https://github.com/iskanderjaiem/vigimail`. Instala Vigimail y reinicia Home Assistant. (Antes de Home Assistant 2026.11, el Marketplace se llama HACS: ⋮ > **Repositorios personalizados**, tipo **Integración**.)
2. Ve a **Configuración > Dispositivos y servicios > Añadir integración** y elige **Vigimail**.
3. Escribe tu dirección. Vigimail encuentra el servidor de correo y te dice dónde conseguir una *contraseña de aplicación* si tu buzón la pide, como Gmail, iCloud y Yahoo.
4. Elige lo que puede leer: todos tus correos menos la publicidad, o solo los que tú indiques.
5. Abre **Vigimail** en el menú. Si Home Assistant aún no tiene una IA, la página te ayuda a añadirla.

<details>
<summary>Sin el Marketplace</summary>

Copia la carpeta `custom_components/vigimail` en la carpeta `custom_components` de tu configuración, reinicia Home Assistant y sigue con el paso 2.
</details>
<!-- ha-marketplace:exclude-end -->

## Tus correos siguen siendo tuyos

- **Solo lectura.** Vigimail no puede enviar, mover ni borrar un correo, ni marcarlo como leído.
- **Ningún servidor nuestro.** Tu contraseña y unas pocas notas breves se quedan en tu Home Assistant.
- **La IA la eliges tú.** Con una local, nada sale de casa. Una en línea recibe el texto de los correos, sin enlaces ni números de cuenta. Los correos con un código de acceso se dejan aparte. Google [puede usar lo que envías](https://ai.google.dev/gemini-api/terms) con una clave gratuita, salvo en el Espacio Económico Europeo, Suiza y el Reino Unido.
- **Nadie juega con tu casa.** Los remitentes falsos se descartan, igual que las horas y los importes que no están en el correo. Las cerraduras, las puertas de garaje y las alarmas no están en la lista.

## Conviene saberlo

- **Gratis y de código abierto.** Basta una clave gratuita de [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation): una petición lee hasta ocho correos, y Vigimail reparte sus peticiones a lo largo del día, dentro de un límite que tú eliges.
- **Rápido.** Con Gmail y la mayoría de los buzones, tu casa reacciona unos segundos después del correo. Si no, en 15 minutos como mucho.
- **Otros buzones.** Proton Mail necesita su [Bridge](https://proton.me/mail/bridge) en casa. Outlook.com, Hotmail y Microsoft 365 ya no aceptan contraseñas: reenvía los correos a otro buzón.
- **Más para tus automatizaciones.** Calendarios, sensores, eventos, acciones y blueprints: [mira las recetas](docs/automations.md) (en inglés).
- **¿Sin Home Assistant?** Una [edición para Google Sheets](google-sheets/README.md), más pequeña, revisa Gmail una vez al día (instrucciones en inglés).

## Ayuda

¿Algo no funciona, o tienes una idea? [Cuéntanoslo](https://github.com/iskanderjaiem/vigimail/issues/new/choose). El archivo de diagnóstico no contiene correos, nombres ni importes. Para participar, lee [CONTRIBUTING.md](CONTRIBUTING.md) (en inglés): un buzón y una IA de demostración permiten probarlo todo sin usar los tuyos.

Si Vigimail te ayuda, una estrella en [GitHub](https://github.com/iskanderjaiem/vigimail) ayuda a otros a encontrarlo.

[Licencia MIT](LICENSE). Vigimail no está afiliado a Home Assistant, a Google ni a ningún proveedor de correo.
