# From an email to an action

There are three ways, from the quickest to the most flexible:

1. **On the Vigimail page.** Write what your home should do, and Vigimail makes the automation.
2. **With a blueprint**, for what happens before, during and after something.
3. **In the automation editor**, with the entities, the events and the actions described here.

Entity names depend on your language and on the names of your watches.

## On the page

Say everything in one sentence: *When a parcel is planned, run the Delivery scene 10 minutes before*. Or choose **Run a scenario** under a watch that you already have.

| When | For |
| --- | --- |
| as soon as the email comes | something announced, a new date, a value that changes, a limit, or an email that does *not* come |
| some minutes before, when it starts, when it is over | everything that has a date |
| above or below a value | a price, a balance, a total |

Your home can run a script, a scene or another automation, or turn a light, a switch or a fan on or off. Locks, gates and alarms are not in the list: anybody can send you an email.

The result is an ordinary automation. Open it from the page to add a condition or an action. When you delete the watch on the page, the automations made there go with it.

## Before, during and after

[This blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Faround.yaml) acts before something starts, when it starts, and when it is over. Choose the calendar of a watch, then what your home does.

| Calendar | Before | When it starts | When it is over |
| --- | --- | --- | --- |
| Groceries | 15 minutes: porch light on | robot vacuum back to its dock | porch light off |
| Power cut | 12 hours: battery reserve at 100% | | battery reserve at 20% |
| Guests | 3 hours: guest room at 20 °C | | heating and lights off |
| Trips | | away mode on | away mode off |
| Free hours | | car charger on | car charger off |
| Technician | 15 minutes: say it on the speakers | | |

A whole day starts at midnight: 4 hours before is 8 pm the evening before.

The blueprint follows the emails. When one comes at the last minute, your home gets ready right away. When something is called off, everything is put back.

## Questions and news

Two actions answer in the words of your home, ready to be spoken or shown.

`vigimail.news` gives the news of the day: `text`, and `empty` when nothing matters. The page can already say them every morning. This one does it with the first coffee:

```yaml
automation:
  - alias: My day with the first coffee
    triggers:
      - trigger: state
        entity_id: switch.coffee_machine
        to: "on"
    conditions:
      - condition: time
        after: "06:00:00"
        before: "10:00:00"
    actions:
      - action: vigimail.news
        response_variable: day
      - if: "{{ not day.empty }}"
        then:
          - action: tts.speak
            target:
              entity_id: tts.google_ai_tts
            data:
              media_player_entity_id: media_player.kitchen
              message: "{{ day.text }}"
```

`vigimail.ask` answers a question: `answer`, `found`, and the `emails` it comes from.

```yaml
automation:
  - alias: What is left to pay
    triggers:
      - trigger: time
        at: "18:00:00"
    conditions:
      - condition: time
        weekday: [fri]
    actions:
      - action: vigimail.ask
        data:
          question: What do I have to pay before next Friday?
        response_variable: bills
      - if: "{{ bills.found }}"
        then:
          - action: persistent_notification.create
            data:
              title: To pay
              message: "{{ bills.answer }}"
```

When Vigimail reads all your emails, you also have `calendar.emails` with everything they plan, `sensor.emails_waiting_for_me` with the number of emails that wait for you (the list is in its `emails` attribute), and `sensor.emails_news_of_the_day` with the news in its `text` attribute.

## What a watch gives

| Entity | What it holds |
| --- | --- |
| `calendar.groceries` | the dates and the hours. On while something is going on |
| `sensor.groceries_next_date` | when the next one starts. Attributes: `label`, `end`, `all_day`, `days_left` and `upcoming`, the whole list |
| `event.groceries_last_alert` | the last thing that happened, for your automations |
| `binary_sensor.groceries_alert` | on until you dismiss the alert |

A watch that follows a price or a bill has a sensor with the amount. One that adds up amounts has a sensor with the total.

The event entity tells what happened in `event_type`:

| `event_type` | When |
| --- | --- |
| `scheduled` | a new date is in the calendar, or a date moved. This one is only for automations, nobody is disturbed |
| `happened` | an email announces what you wait for |
| `cancelled` | an email calls a date off |
| `due` | a date is coming up, if you asked for a reminder |
| `missing` | an expected email did not come |
| `changed` | a value is not what it was |
| `new_item` | a contract or a line nobody knew yet |
| `limit` | a total passed your limit |
| `summary` | a month or a year is over |
| `unreadable` | an email could not be read with certainty |

`message` is a sentence ready to be shown or spoken. Depending on the event you also get `label`, `start`, `end`, `days`, `old`, `new`, `old_value`, `new_value`, `percent`, `total`, `subject`, `sender` and `email_date`.

## Recipes

### Let the children sleep when school is closed

The calendar stays on all day, so one condition is enough. Made from *Look out for days without school*.

```yaml
automation:
  - alias: Wake the children
    triggers:
      - trigger: time
        at: "07:00:00"
    conditions:
      - condition: time
        weekday: [mon, tue, wed, thu, fri]
      - condition: state
        entity_id: calendar.days_without_school
        state: "off"
    actions:
      - action: light.turn_on
        target:
          entity_id: light.children
        data:
          transition: 600
          brightness_pct: 60
```

### Wake up for the next shift

Made from *Put my work shifts in the calendar*.

```yaml
automation:
  - alias: Wake up for work
    triggers:
      - trigger: calendar.event_started
        target:
          entity_id: calendar.work_shifts
        options:
          offset:
            hours: 1
            minutes: 30
          offset_type: before
    actions:
      - action: light.turn_on
        target:
          entity_id: light.bedroom
        data:
          transition: 900
          brightness_pct: 100
```

### Shut the server down before a power cut

Made from *Look out for planned power cuts*.

```yaml
automation:
  - alias: Shut the server down before a power cut
    triggers:
      - trigger: calendar.event_started
        target:
          entity_id: calendar.power_cut
        options:
          offset:
            minutes: 10
          offset_type: before
    actions:
      - action: button.press
        target:
          entity_id: button.server_shutdown
```

### Come back to a warm home

Made from *Put my trips in the calendar, from departure to return*.

```yaml
automation:
  - alias: Heat before we are back
    triggers:
      - trigger: calendar.event_ended
        target:
          entity_id: calendar.trips
        options:
          offset:
            hours: 3
          offset_type: before
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.living_room
        data:
          temperature: 20
```

### Close the water when a leak is announced

Made from *Look out for leaks seen by my water company*.

```yaml
automation:
  - alias: Close the water
    triggers:
      - trigger: event.received
        target:
          entity_id: event.water_leak_last_alert
        options:
          event_type: [happened]
    actions:
      - action: valve.close_valve
        target:
          entity_id: valve.water
```

### Turn a light red when an email does not come

Made from *Tell me if my NAS stops sending its backup report*. The alert goes away by itself when the next report comes.

```yaml
automation:
  - alias: Show that the backup is missing
    triggers:
      - trigger: state
        entity_id: binary_sensor.nas_backup_alert
        to: "on"
    actions:
      - action: light.turn_on
        target:
          entity_id: light.desk
        data:
          color_name: red
```

### Give the price of electricity to the Energy dashboard

Ask for *The price of my kWh*. The sensor of this watch holds the last price your supplier announced, such as 0.2146 €/kWh. In the settings of the Energy dashboard, edit your grid consumption, choose *Use an entity with current price* and pick it.

### Say every alert in the kitchen

Alerts are also sent on the event bus, as `vigimail_alert`, with the name of the watch in `watch` and the kind of alert in `type`.

```yaml
automation:
  - alias: Say it in the kitchen
    triggers:
      - trigger: event
        event_type: vigimail_alert
    conditions:
      - condition: time
        after: "08:00:00"
        before: "21:00:00"
    actions:
      - action: tts.speak
        target:
          entity_id: tts.google_ai_tts
        data:
          media_player_entity_id: media_player.kitchen
          message: "{{ trigger.event.data.watch }}: {{ trigger.event.data.message }}"
```

[Another blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Falert.yaml) does it for the watches and the kinds of alert you choose.

## Cards

Your day, and everything that is coming:

```yaml
type: vertical-stack
cards:
  - type: markdown
    title: Your day
    content: "{{ state_attr('sensor.emails_news_of_the_day', 'text') }}"
  - type: calendar
    initial_view: listWeek
    entities:
      - calendar.emails
```

What your watches want to tell you:

```yaml
type: markdown
title: Inbox
content: >
  {% set ns = namespace(quiet=true) %}
  {% for id in integration_entities('vigimail') if state_attr(id, 'watch_id') and is_state(id, 'on') %}
  {% set ns.quiet = false %}
  **{{ device_attr(id, 'name_by_user') or device_attr(id, 'name') }}** {{ state_attr(id, 'message') }}

  {% endfor %}
  {{ 'All quiet.' if ns.quiet }}
```

## Voice

Turn on *Answer aloud* on the page. What happens next depends on your [assistant](https://www.home-assistant.io/voice_control/).

- **The one that comes with Home Assistant** understands questions such as *When does my parcel arrive?*, *What do I still have to pay?*, *What does my day look like?* or *Ask my emails when the plumber comes*, in English, French, German, Spanish, Italian and Dutch.
- **One that uses an AI** understands every way to ask. It turns to Vigimail when the answer may be in an email, and only gets a short answer, never the emails themselves.

It can also create watches. `vigimail.add_watch` turns a sentence into a watch: put it in a script, and expose the script to your assistant.

```yaml
script:
  watch_my_inbox:
    alias: Watch my inbox
    description: Watches the emails the person describes, for example grocery deliveries.
    fields:
      request:
        description: What to watch, in the person's own words
        required: true
        selector:
          text:
    sequence:
      - action: vigimail.add_watch
        data:
          instruction: "{{ request }}"
        response_variable: watch
      - stop: Done
        response_variable: watch
```

The answer holds the `name` of the watch, its `kind`, and how many past emails it found (`emails_found`).
