<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Pregunta a tu casa por tus correos
</h1>

<p align="center"><b>Responde en voz alta, resume tu día por la mañana y actúa cuando un correo lo dice.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Pruebas"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Versión"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 o posterior">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/iskanderjaiem/vigimail" alt="Licencia MIT"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · Español · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

*¿Cuándo llega mi paquete? ¿Qué me queda por pagar? ¿A qué hora sale mi tren el lunes?* Tus correos lo saben. Ahora tu casa puede decírtelo.

**Vigimail es una integración de [Home Assistant](https://www.home-assistant.io) que lee tu buzón con la IA que elijas.** Haz una pregunta, escucha tu día en el desayuno o une un correo a una escena. Todo ocurre en una página del menú, sin una línea de código.

Funciona con Gmail, iCloud, Yahoo, Proton Mail y la mayoría de los buzones con IMAP. La IA la eliges tú: Google Gemini, OpenAI, Claude o un modelo local con Ollama.

<div align="center">

![Una pregunta sobre un paquete recibe su respuesta. Después, una frase une los próximos paquetes a un script, 10 minutos antes de que lleguen](docs/images/ask.gif)

</div>

## Preguntar, escuchar, actuar

**Preguntar.** Escribe una pregunta en la página de Vigimail o hazla al [asistente de voz](https://www.home-assistant.io/voice_control/) de tu casa, en un dispositivo de voz o en el teléfono. Obtienes el día, la hora o el importe. Si tus correos no lo dicen, Vigimail te lo dice.

**Escuchar.** Cada mañana, un altavoz puede resumir tu día en unas frases: las entregas, las citas, quién espera una respuesta, lo que queda por pagar. Tú eliges la hora y la habitación. Puede esperar a que entre alguien, y se calla cuando nada importa.

**Actuar.** Escribe *Cuando haya un paquete previsto, activa la escena Entrega 10 minutos antes*. Vigimail encuentra esos correos, muestra lo que ha entendido y crea una automatización normal que puedes abrir y cambiar. Si otro correo mueve la entrega, tu casa se adapta.

![La página de Vigimail: la respuesta a una pregunta, las noticias del día, lo que te espera y lo que viene](docs/images/page.png)

## 10 ideas para empezar

| | Preguntas, o escribes | Tu casa |
| ---: | --- | --- |
| 1 | *¿Cuándo llega mi paquete?* | da el día y la franja, sea cual sea la tienda o el transportista |
| 2 | *¿Cómo es mi día?* | cuenta las entregas, las citas y lo que corre prisa. Por sí sola cada mañana, si quieres |
| 3 | *¿Qué me queda por pagar?* | enumera las facturas que te esperan, con su importe y el último día |
| 4 | *¿Quién espera mi respuesta?* | nombra a las personas, no a los boletines |
| 5 | *¿A qué hora sale mi tren el lunes?* | encuentra el billete, aunque lo compraras hace dos meses. Pregunta también por el localizador |
| 6 | *Cuando haya un paquete previsto, activa la escena Entrega 10 minutos antes* | lo hace con cada paquete, aunque cambie la franja |
| 7 | *Cuando mi factura de internet pase de 40 €, enciende la lámpara del escritorio* | sigue cualquier importe que vuelve en tus correos: un precio, una tarifa, un saldo |
| 8 | *Avísame si no llega el informe de la copia de seguridad nocturna* | nota el correo que falta |
| 9 | *Pon mis turnos de trabajo en el calendario* | lo mantiene al día, para tu tableta de pared y tu despertador |
| 10 | *Cuando se anuncie un corte de luz, carga la batería la noche anterior* | se prepara mientras piensas en otra cosa |

Las preguntas 1 a 5 también funcionan en voz alta. Usa tus propias palabras, en tu idioma. Escriba quien escriba y sea como sea el correo, la IA encuentra los días, las horas y los importes, y Vigimail los comprueba en el correo.

## Qué lo hace diferente

| | Los demás | Vigimail |
| --- | --- | --- |
| Gmail, Gemini y otros asistentes | responden en una pantalla, cuando los abres | responde en la habitación, habla primero por la mañana y actúa en tu casa |
| La [integración IMAP](https://www.home-assistant.io/integrations/imap) | te da el texto de cada correo. Tú escribes una plantilla para cada formato | entiende tu pregunta o tu frase, con cualquier formato |
| [Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages) | sigue los paquetes de los transportistas que conoce | lee cualquier remitente, sobre cualquier cosa. Se complementan bien |
| Una integración por tienda o por compañía | existe para unas pocas y falla cuando cambia su web | funciona con todas las que envían correos |

<!-- ha-marketplace:exclude-start -->
## Instalar

Necesitas Home Assistant 2026.8 o posterior.

[![Abrir Vigimail en el Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Abre el Marketplace (HACS antes de Home Assistant 2026.11), luego ⋮ > **Repositorios personalizados**.
2. Añade `https://github.com/iskanderjaiem/vigimail` como **Integración** y descarga Vigimail.
3. Ve a **Configuración > Dispositivos y servicios > Añadir integración** y elige **Vigimail**.

<details>
<summary>Sin el Marketplace</summary>

Copia la carpeta `custom_components/vigimail` en la carpeta `custom_components` de tu configuración, reinicia Home Assistant y sigue con el paso 3.
</details>
<!-- ha-marketplace:exclude-end -->

## Configurar

1. **Tu buzón.** Escribe tu dirección. Vigimail encuentra el servidor de correo y te dice dónde obtener la contraseña. Gmail, iCloud y Yahoo piden una *contraseña de aplicación*: se crea en un minuto y se puede revocar cuando quieras.
2. **Lo que puede hacer.** Leer todos tus correos salvo la publicidad, para conocer tu día, o solo los que tú digas. Responder en voz alta, o solo en su página.
3. **Una IA.** Vigimail usa una que ya tenga tu Home Assistant: [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) con una clave gratuita, [OpenAI](https://www.home-assistant.io/integrations/openai_conversation), [Claude](https://www.home-assistant.io/integrations/anthropic), [Ollama](https://www.home-assistant.io/integrations/ollama) o [llama.cpp](https://www.home-assistant.io/integrations/llama_cpp) en tu propio ordenador, o cualquier otra que ofrezca [tareas de IA](https://www.home-assistant.io/integrations/ai_task). Sin IA, Vigimail también sabe notar un correo que no llega.
4. **Eso es todo.** Abre **Vigimail** en el menú: unos minutos después, tu día está ahí.

## En todo Home Assistant

La página es solo el principio. Vigimail también añade:

- un **calendario** con todo lo que anuncian tus correos, y sensores para lo que te espera y para las noticias del día, listos para tus paneles;
- un **dispositivo por vigilancia**, con su calendario, el importe o el total con sus valores pasados, y un evento cuando algo se planea, cambia, se cancela o falta;
- un **aviso** en tus teléfonos, cuando quieras uno;
- dos **acciones**, `vigimail.ask` y `vigimail.news`, para tus propios scripts.

[Las recetas](docs/automations.md) (en inglés) muestran qué hacer con ellos, y [un blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Faround.yaml) se ocupa del antes, el durante y el después de un evento.

## Pocas peticiones a la IA, a propósito

Buscar correos nuevos no usa ninguna IA: Vigimail lo hace por sí mismo, en cuanto tu servidor de correo anuncia uno, y cada 15 minutos.

Si le dejas leer todos tus correos, aparta la publicidad, lee los demás una sola vez, hasta ocho a la vez, y solo guarda una nota breve de cada uno. Las noticias del día necesitan una petición más; una pregunta, una o dos.

Las vigilancias son aún más ligeras. Después de dos facturas del mismo remitente, Vigimail recuerda dónde está escrito el importe y lee las siguientes por su cuenta. La IA vuelve para confirmar un cambio antes de avisarte y para comprobar uno de cada diez correos.

Un límite diario, 60 peticiones por defecto, te evita sorpresas. Nunca bloquea tus preguntas.

## Tus correos siguen siendo tuyos

- **Solo lectura.** Vigimail no puede enviar, mover ni borrar un correo, y ni siquiera lo marca como leído.
- **Ningún servidor nuestro.** Tu contraseña y las notas breves que Vigimail guarda 45 días se quedan en tu Home Assistant.
- **Lo que ve la IA.** Si lo aceptas, el texto de tus correos salvo la publicidad, sin enlaces y con los números de cuenta y de tarjeta ocultos. Si no, solo los correos que corresponden a una vigilancia y, al crear una, una lista de remitentes y asuntos entre los que elegir.
- **Sin códigos de acceso.** Los correos que traen un código de un solo uso se dejan aparte: ni la IA ni tu altavoz los reciben.
- **Quién puede preguntar.** La página es para los administradores de tu Home Assistant. Cualquiera en casa puede preguntar en voz alta, salvo que lo desactives.
- **La IA la eliges tú.** Con una local, nada sale de casa. Las que están en línea tienen sus propias reglas. Google, por ejemplo, [puede usar lo que envías](https://ai.google.dev/gemini-api/terms) con una clave gratuita y pide no enviar información personal, salvo en el Espacio Económico Europeo, Suiza y el Reino Unido, donde las claves gratuitas siguen las reglas de las de pago.

## Buzones

| Buzón | Acceso |
| --- | --- |
| Gmail, Google Workspace, iCloud, Yahoo, AOL | con una contraseña de aplicación |
| Proveedores de internet, tu propio dominio | el servidor se encuentra solo, o lo escribes tú |
| Proton Mail | con [Proton Mail Bridge](https://proton.me/mail/bridge) en casa |
| Outlook.com, Hotmail, Microsoft 365 | no directamente: Microsoft ya no acepta contraseñas. Reenvía los correos que quieras seguir a otro buzón |
| Tuta | no, no tiene acceso IMAP |

## Preguntas

### ¿Funciona con Gmail?

Sí, con una contraseña de aplicación. No hay que crear ningún proyecto de Google Cloud. Vigimail también ve los correos que un filtro saca de la bandeja de entrada.

### ¿Es gratis?

Sí, y de código abierto. Una IA local no cuesta nada. Una clave gratuita de Google Gemini tampoco: cuando se alcanza su límite diario, tus correos esperan.

### ¿Qué asistente de voz necesito?

Ninguno para la página. Para preguntar en voz alta, cualquier [asistente de Home Assistant](https://www.home-assistant.io/voice_control/), en el teléfono o en un dispositivo de voz. El básico conoce las preguntas habituales en seis idiomas. Uno que use una IA las entiende todas.

### ¿Es rápido?

Una pregunta tarda unos segundos. Con Gmail y la mayoría de los buzones, una vigilancia lee un correo unos segundos después de llegar. Si no, en menos de 15 minutos.

### ¿Puede un correo engañar a mi casa?

Cualquiera puede escribirte, así que Vigimail es prudente. Un correo con un remitente falso se deja de lado cuando tu proveedor lo detecta. Una hora o un importe que no está en el correo se rechaza, igual que una fecha que lo contradice. Solo el remitente de una fecha puede cambiarla. La IA no tiene herramientas y solo responde a preguntas, y los enlaces nunca llegan a tus avisos.

Aun así, una IA puede equivocarse, y cualquiera puede escribirte. Por eso la página no ofrece cerraduras, puertas ni alarmas.

### ¿Y sin Home Assistant?

Una [edición para Google Sheets](google-sheets/README.md), más pequeña, revisa un buzón de Gmail una vez al día. Solo necesita una cuenta de Google (instrucciones en inglés).

## Ayuda

- ¿Algo no funciona? [Cuéntanoslo](https://github.com/iskanderjaiem/vigimail/issues/new/choose), con el archivo de diagnóstico (Vigimail > ⋮ > *Descargar diagnósticos*). No contiene correos, nombres ni importes.
- ¿Quieres ayudar? Lee [CONTRIBUTING.md](CONTRIBUTING.md) (en inglés). Un buzón y una IA de demostración permiten probarlo todo sin usar los tuyos.
- ¿Tu casa ya lee tus correos? Una estrella en [GitHub](https://github.com/iskanderjaiem/vigimail) ayuda a otros a encontrar Vigimail.

[Licencia MIT](LICENSE). Vigimail no está afiliado a Home Assistant, a Google ni a ningún proveedor de correo.
