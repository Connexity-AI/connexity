# Retell calls

Connexity has a built-in mapping for Retell. Every Retell call it sees is converted to a
[trace](./trace-schema.md), and Retell's original payload is kept beside it, unmodified.

Calls arrive two ways.

## Pull

When an agent is linked to a Retell account and a Retell agent, Connexity pulls its
calls on request ("Refresh") and in the background when the Calls screen is opened and
the list is stale. Nothing to set up.

## Webhook

A webhook makes calls arrive as they end. Connexity does not configure Retell; you (or
your assistant) add the webhook in Retell:

```
POST {CONNEXITY_URL}/api/v1/webhooks/retell/{integration_id}
```

`integration_id` is the id of the Retell account connected in Connexity
(`GET /api/v1/integrations/`).

- **Use the API key with the "webhook" badge.** Retell signs each webhook with that key
  only. Connexity verifies the signature with the key the account was connected with,
  so if a different key was connected, every webhook is refused with 401 and calls
  arrive by pull only.
- A request is refused when the signature is missing or wrong, or its timestamp is more
  than five minutes from now.
- `call_ended` and `call_analyzed` are stored. `call_analyzed` arrives second for the
  same call and replaces the first trace, adding the analysis as outputs.
- Every other event, and a call for a Retell agent that is not linked to a Connexity
  agent, is answered with 200 and ignored, so Retell does not retry.

## What becomes what

| Trace | From Retell |
|---|---|
| `external_id`, `started_at`, `ended_at` | `call_id`, `start_timestamp`, `end_timestamp` |
| `channel`, `direction`, `parties` | `call_type`, `direction`, `from_number`, `to_number` |
| `end_reason`, `end_reason_detail` | `disconnection_reason`, grouped onto the fixed list; the original text is kept |
| `inputs` | `retell_llm_dynamic_variables` |
| `components` | the agent: `agent_id`, `agent_name`, `agent_version` |
| `events` | `transcript_with_tool_calls` |
| `outputs` | `call_analysis` and `collected_dynamic_variables` |
| `recording_url` | `recording_url` |
| `extensions` | latency, cost, token usage, `metadata`, the log link, call status |

Events:

- Speech by `agent`, `user` and `transfer_target` becomes utterances with speakers
  `agent`, `caller` and `other`. Times come from the word timings.
- A tool invocation and its result are joined into one tool call. With no logged result
  the status is `no_result`; with a result marked unsuccessful it is `error`.
- Node transitions, keypad presses and anything else in the timeline become markers.
- **Latency parts** come from the call's log (`public_log_url`), read once per call in
  the scheduled pull, for new calls and for calls stored before. Retell writes one line
  per answer it timed: `Latency for response_id: 5 - e2e: 2118 asr: 170 llm: 711 tts:
  177`, in milliseconds. Each agent turn carries the same number
  (`metadata.response_id`), so a line ties to its answer exactly.
  - The answer is the first agent turn after the caller stops that no tool call
    follows; an agent turn before it that a tool call follows is speech inside the
    wait.
  - With a line: speech to text and the model before the first tool, each tool from its
    own timestamps, agent speech from its word timings, then the model after the last
    tool and the voice. Whatever is left is unexplained.
  - With no line (the greeting, and often an answer right after a tool): tools and
    agent speech only, the rest unexplained. No part is estimated.
  - Only the numbers are kept, never the log's text. A log that cannot be fetched or
    read leaves the call without parts, and the pull counts it (`call_latency`).
- **Turn-taking settings** come from the agent version Connexity keeps:
  `responsiveness`, `enable_dynamic_responsiveness`, `interruption_sensitivity`,
  `denoising_mode`, `stt_mode` and `reminder_trigger_ms`.
- **Events are ordered by start time.** Retell lists overlapping speech in the order it
  finished recognising it, so its own order is not always the order things began. An
  item with no time stays right after the item it followed.
- Retell logs every tool call, so the trace sets `reports_tool_calls`: no tool call
  events means the agent made none.

A call that never connected has no start time; it is placed at the moment it ended and
has no events.

## Realtime agents

An agent whose Retell LLM or conversation flow runs on a speech-to-speech model
(`model_config.type` "s2s", such as `gpt-realtime`) is observed like any other, with
these differences:

- **Latency parts.** Retell logs its answers as `Latency for response_id: 5 - e2e: 1500
  asr: 200 s2s: 1250`. The wait is speech to text (`asr`), then the model (`s2s`, from
  asking the model to its first sound), then tools and agent speech as above. There is
  no voice part: the model makes the sound itself. When `asr` and `s2s` together are
  longer than the wait, the model gets what is left.
- **The model** is `model_config.primary.model`. Switching models, or between a text
  and a realtime model, is a model change, not a prompt change.
- **No token usage.** Retell does not report `llm_token_usage` for realtime calls, and
  Connexity shows none.
- **Timing checks.** Word timings on realtime calls matched Retell's own `e2e` on the
  calls checked (5 of 6 answers exactly), so slow responses are measured as for any
  other call.
- **Text tests** run the agent's prompt, tools and flow through Retell's text
  playground. They do not exercise the realtime model's audio, turn-taking or voice,
  and Retell does not say which model its playground uses for a realtime agent.
