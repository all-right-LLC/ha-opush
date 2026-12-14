# Opush for Home Assistant

Send push notifications from Home Assistant to your iPhone, Apple Watch, Mac, and Android devices with [Opush](https://opu.sh). Ask a question from an automation and branch on the answer, attach buttons, raise escalating alerts, and recall pushes when they no longer apply.

[![HACS](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz)

Made by All Right LLC.

## What it does

- A **notify entity** for each push key, so `notify.send_message` works like any other notifier.
- **Actions** for the full feature set:
  - `opush.send`: title, subtitle, level, group, link, image, sound, ID, up to two buttons, repeating sound, and escalating alerts. Returns the server response.
  - `opush.recall`: removes a push you sent with an `id`.
  - `opush.ask`: pushes a question with up to four options and/or a text field, waits for the answer, and returns it to your automation.
- Works with the hosted service at `https://opu.sh`, team channels, and company (enterprise) servers.

## Requirements

- Home Assistant 2026.10.4 or newer.
- The Opush app on your device and its push URL (Receive tab in the app). It looks like `https://opu.sh/YOUR_KEY`. The key is the 22 letters and digits after `https://opu.sh/`.

## Installation

### HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=all-right-LLC&repository=ha-opush&category=integration)

1. Click the button above, or open HACS and search for **Opush**.
2. Download it.
3. Restart Home Assistant.
4. Go to **Settings > Devices & services > Add integration** and choose **Opush**.

### Manual

1. Download the latest release and copy `custom_components/opush` into the `custom_components` folder of your Home Assistant configuration directory.
2. Restart Home Assistant.

## Setup

1. Go to **Settings > Devices & services > Add integration** and choose **Opush**.
2. Paste your push URL (or only the key).
3. Optional: a server URL (see [Enterprise servers](#enterprise-servers)) and a name. The name becomes the name of the notify entity, for example `notify.phone` for "Phone".

Setup checks that the server answers its health check (`/healthz`). It doesn't send a push. Add one entry per device or team channel. The same key can't be added twice. To change the key, server, or name later, choose **Reconfigure** on the entry.

Treat the push URL like a password: anyone who has it can send you pushes. If it leaks, create a new one in the app and reconfigure the entry.

## Notify entity

```yaml
action: notify.send_message
target:
  entity_id: notify.phone
data:
  title: Washer
  message: The laundry is done.
```

## Actions

Every action takes `config_entry_id`, the Opush entry to use. In the automation editor you pick it from a list. In YAML, copy the ID from the entry's URL in **Settings > Devices & services**.

### opush.send

| Field | Description |
|---|---|
| `message` | Required. The body. |
| `title`, `subtitle` | Notification title and the line below it. |
| `level` | `passive` (no sound), `active` (default), or `time_sensitive` (breaks through Focus; `timeSensitive` also works). |
| `group` | Groups notifications in Notification Center and in the inbox. |
| `url` | Opened when you tap the notification. |
| `image` | URL of an image to attach. |
| `sound` | Sound name, such as `chime` or `alarm`. |
| `id` | A push with the same `id` replaces the earlier one. Use it with `opush.recall`. |
| `buttons` | Up to two buttons: `title`, `url`, and optionally `method` (`GET` or `POST`) to send the request in the background instead of opening the link. |
| `call` | Repeat the sound for about 30 seconds. |
| `escalate` | Keep alerting (push, call alert, text, phone call) until someone acknowledges. Texts and phone calls depend on your plan. |

```yaml
alias: Garage left open
triggers:
  - trigger: state
    entity_id: cover.garage_door
    to: open
    for: "00:15:00"
actions:
  - action: opush.send
    data:
      config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
      title: Garage
      message: The garage door has been open for 15 minutes.
      level: time_sensitive
      group: home
      id: garage-open
      url: https://my.home-assistant.io/redirect/entities/
      buttons:
        - title: Close it
          url: https://example.duckdns.org/api/webhook/close-garage
          method: POST
```

With `response_variable` you get the server response:

```yaml
- action: opush.send
  data:
    config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
    message: Backup finished
  response_variable: push
- action: system_log.write
  data:
    message: "Opush said {{ push.message }}"
```

For something that must not be missed, use `escalate`:

```yaml
- action: opush.send
  data:
    config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
    title: Water leak
    message: Water detected under the sink.
    level: time_sensitive
    id: leak-kitchen
    escalate: true
```

### opush.recall

Removes a push sent with an `id` from your devices. It also cancels a scheduled push or an escalating alert with that `id`.

```yaml
alias: Garage closed again
triggers:
  - trigger: state
    entity_id: cover.garage_door
    to: closed
actions:
  - action: opush.recall
    data:
      config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
      id: garage-open
```

### opush.ask

Pushes a question and waits for the answer. The automation pauses until someone answers or the `timeout` (60 to 3600 seconds, default 300) runs out. The action must be called with `response_variable`.

| Field | Description |
|---|---|
| `title` | Required. The question. |
| `message` | More context under the question. |
| `options` | Up to four answers to choose from. |
| `allow_text` | Allow a typed answer. You need `options`, `allow_text`, or both. |
| `timeout` | Seconds to wait. After that the question is removed from the device. |

The response:

| Key | Description |
|---|---|
| `status` | `answered`, `expired` (nobody answered in time), or `cancelled` |
| `option` | The chosen option, or `null` |
| `option_index` | Its position, starting at 0, or `null` |
| `text` | The typed answer, or `null` |

If the automation is stopped while waiting, the question is removed from the device. Questions go to one device, so they don't work with a team channel entry.

```yaml
alias: Ask before closing the garage
triggers:
  - trigger: time
    at: "22:00:00"
conditions:
  - condition: state
    entity_id: cover.garage_door
    state: open
actions:
  - action: opush.ask
    data:
      config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
      title: The garage is still open. Close it?
      options:
        - Close
        - Leave open
      timeout: 600
    response_variable: answer
  - choose:
      - conditions:
          - condition: template
            value_template: "{{ answer.option == 'Close' }}"
        sequence:
          - action: cover.close_cover
            target:
              entity_id: cover.garage_door
      - conditions:
          - condition: template
            value_template: "{{ answer.status == 'expired' }}"
        sequence:
          - action: cover.close_cover
            target:
              entity_id: cover.garage_door
          - action: opush.send
            data:
              config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
              message: No answer, so the garage was closed.
```

With a text answer:

```yaml
- action: opush.ask
  data:
    config_entry_id: 01JXXXXXXXXXXXXXXXXXXXXXXX
    title: Leave a note for the cleaner?
    allow_text: true
  response_variable: note
- if:
    - condition: template
      value_template: "{{ note.text }}"
  then:
    - action: input_text.set_value
      target:
        entity_id: input_text.cleaner_note
      data:
        value: "{{ note.text }}"
```

## Team channels

Paste a channel URL (`https://opu.sh/c/CHANNEL_KEY`) to push to everyone in a team channel. `notify.send_message`, `opush.send`, and `opush.recall` work with channels. `opush.ask` needs a device key.

## Enterprise servers

For a company server, paste the push URL it gives you, for example `https://push.example.com/api/YOUR_KEY`: the server and its path prefix are taken from the URL. Or paste the key and set **Server URL** to `https://push.example.com/api`. Servers that use Basic Auth aren't supported yet.

## Privacy

- The integration talks only to the Opush server you configured. It sends what you put in a push or question, nothing else.
- The push key is stored in Home Assistant's configuration like other credentials. It is never written to the log, and diagnostics redact it.
- See the [Opush privacy policy](https://opu.sh/privacy).

## Removing the integration

1. Go to **Settings > Devices & services > Opush**, open the menu of each entry, and choose **Delete**.
2. If you installed it with HACS, remove it in HACS and restart Home Assistant. If you installed it by hand, delete `custom_components/opush` and restart.

Removing the integration doesn't change anything in the Opush app. Your push URL keeps working.

## Support

Report problems at [GitHub issues](https://github.com/all-right-LLC/ha-opush/issues), or write to support@allright.dev. More about Opush: [opu.sh/docs](https://opu.sh/docs).

## License

MIT, © 2026 All Right LLC.
