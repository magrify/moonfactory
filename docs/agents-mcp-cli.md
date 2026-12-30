# Moonfactory for agents: remote MCP and CLI

Remote MCP runs at `https://moonfactory.app/mcp`. It uses Streamable
HTTP and JSON-RPC. Your API key, account, and balance match the
website. There is no agent wallet. Free lanes spend free
generations.

Sign in. Open the account menu and choose API. Create a named key.
It shows once and has full account power. Keep it in an environment
variable or credential store. Never commit it or put it in a URL.

## Spend safety

Generation takes two calls.

1. Quote or plan first. It charges and creates nothing. You get
   exact cents and a signed token for 15 minutes. Blocked jobs get
   no token. Agents cannot trigger an unpriced auto reload.
2. Create with the token, `confirm_spend: true`, `max_cents`, and
   `idempotency_key`. The server quotes again and refuses moved
   terms. The same key and request replay safely. A different
   request conflicts. Failed attempts never retry silently.

Show exact cents and generation count first. Wait for clear
approval before creating or rendering. Spend tools carry destructive
annotations.

## Tools

| Tool | What it does | Spends |
|---|---|---|
| `list_models` | Catalog with sizes, lengths, controls, availability (`kind`, `query`, `available_only`, `limit`, `offset`) | No |
| `get_model` | One model's full entry | No |
| `get_balance` | Plan, balance cents, free generations, included budget | No |
| `list_characters` | Saved character and element ids, no picture data | No |
| `quote_character` | Check one to ten owned image jobs or photo uploads | No |
| `create_character` | Save the exact quoted character with approval | 0 cents, no generation |
| `update_character` | Edit name, notes, or stock voice | 0 cents, no generation |
| `add_character_element` | Add one words only outfit, prop, or location | 0 cents, no generation |
| `quote_video` / `quote_image` | Exact quote plus signed token for a customer API request body | No |
| `create_video` / `create_image` | Create the exact quoted job with approval | Yes |
| `quote_template` | Quote a studio template. Uploads use an owned id | No |
| `render_template` | Queue the exact quoted studio template with approval | 0 cents, one generation |
| `quote_assembly` | Check two to twelve of your finished clips, in order | No |
| `create_assembly` | Put the exact quoted clips together with approval | 0 cents, no generation |
| `get_short_options` | Script short voices, styles, limits, and caps | No |
| `quote_short` | Quote a finished script. Length is an estimate | No |
| `create_short` | Queue the exact quoted script with approval | 0 cents, one generation |
| `get_clip_options` | Clip counts, lengths, captions, layouts, and limits | No |
| `quote_clip` | Quote clipping one owned upload | No |
| `create_clip` | Queue the exact quoted upload with approval | Yes |
| `quote_clone` | Quote one owned finished video with one saved character | No |
| `create_clone` | Queue the exact quoted Clone with approval | Yes, one generation |
| `get_job` / `list_jobs` | Your own jobs and status. Totals cover the whole library. `section` videos or images with `offset` pages older work, and `next_offset` names the next page. The CLI takes `jobs --section videos --offset 50` | No |
| `list_workflows` | `ad`, `ugc`, `product_shot`, `social` | No |
| `plan_workflow` | One real job plan on a real lane, quoted exactly | No |
| `execute_workflow` | Execute the exact quoted plan with approval | Yes |
| `plan_scenes` | A brief becomes scenes, a shot list, checkpoints, a decision log, and exact per-scene quotes | No |
| `breakdown_reference` | Shot words you supply become a breakdown and an original remake plan | No |
| `explainer_spec` | A scene spec for a real studio template, cleaned by its own field rules | No |
| `reverse_prompt` | A description becomes a prompt and shot list | No |
| `find_content` | Video factory discovery: score candidates by outlier ratio and corpus pull | No |
| `judge_content` | Judge a post yes/no plus why into the corpus | No |
| `list_corpus` | The corpus, searches, swipe file, and saved scripts | No |
| `factory_script` | An idea becomes a script in the account's voice | No |
| `factory_plan` | Plan and quote a factory script on Moonfactory's own lanes | No |
| `make_post_drafts` | Per-platform post drafts for a finished job; posts nothing | No |
| `list_post_queue` | The post queue with statuses and blockers | No |

## Planning tools, and what they cannot do

Planning is deterministic and free. No model reads your brief. No
media is watched. No address is fetched. Nothing is stored. Results
name their limits.

- `plan_scenes` uses exact `beats` first. Else it splits the brief
  by sentence. A template holds a brief with too few sentences. It
  returns scenes, camera words, a shot list, checkpoints, and a
  decision log. Checkpoint ids are `plan_review`, `quotes`,
  `spend_approval`, `execution`, `output_review`, and `assembly`.
  Scenes get exact quotes and tokens by default. A total needs every
  scene spendable. Blocked scenes have no token or price. Quotes
  reserve nothing. Creates quote again.
- There is no batch execute. There is no shared hold or refund.
  Create one approved job at a time. Requote refusals. Once clips
  finish, `quote_assembly` and `create_assembly` can put your own
  clips together in order. Assembly takes job ids only. It costs
  0 cents and counts no generation.
- `breakdown_reference` uses supplied shot words. It can add your
  own job record through `source_job_id`. It never reads a file or
  link. No shots returns a blank template. A `remake_subject` plans
  an original remake. Prompts refuse reference people, logos,
  dialogue, music, and text. Studio Clone handles real sources
  behind paid gates.
- `explainer_spec` maps fields to `explainer`, `explainer_pop`,
  `explainer_energy`, `diagram`, `chart`, `bars3d`, `story`,
  `kinetic`, `title`, `promo`, `stat`, `laptopreveal`, `sting`,
  `intro`, `outro`, `turntable3d`, `globe3d`, `citypin3d`,
  `house3d`, `logodraw`, `particles`, `vectorscene`, or `stickman`. Template
  rules clean fields. A spec is not a render. Quote, then render
  after approval. Renders cost 0 cents and one generation. Unpaid accounts spend
  a free generation. Paid accounts spend daily template jobs. A spec stays text only.
  No customer code runs.
- `reverse_prompt` uses a description and supplied metadata.
  Nothing was seen or inferred. Missing fields are named. It quotes
  only when `quote` is true.

Provenance lives in `docs/agent-workflows-provenance.md`. No outside
code or text is used.

Request bodies match https://moonfactory.app/api-docs. Catalog
controls name model fields. Unsupported picks refuse plainly.
API key clients can download `GET /api/v1/jobs/{id}/file`. A finished
template job with `has_gif` also carries `gif_url`, and
`GET /api/v1/jobs/{id}/gif` downloads its GIF with the same key.
The CLI writes it with `job JOB_ID --download-gif clip.gif`.
ChatGPT gets a library link. Its OAuth token works only at `/mcp`.

Saved characters ride video and image requests by
`character_id`. Picked outfits, props, and places ride both by
`character_element_ids`. Image models must take reference pictures.
`list_characters` returns only ids, words, counts, and
stored status. It never returns picture
data or hosted addresses. Agents can save a character from
one to ten owned finished image jobs or photo uploads, after a
quote and clear approval. It costs 0 cents and no generation.
A finished file cache may fill. The CLI uploads local PNG or
JPEG photos first. A quote with photos saves temporary owned
uploads, but no character. Unused uploads clear after a week.
MCP takes ids only. Agents can edit name, notes, and stock
voice. They can add words only outfits, props, and locations.
A retry can duplicate an element. List characters before
retrying an uncertain result. Picture changes, element
pictures, sheets, training, and deletion stay on the website.
Hosted copies can fail. The
saved character names its hosted count truthfully.

Upload templates are `captions`, `presenter`, and `showcase3d`.
`laptopreveal` can take a screenshot. MCP takes only an owned
`upload_id`. It never takes a URL, path, or file data. The CLI can
upload a local file first through the customer API.

Script shorts take finished words only. Topic writing and voice
cloning stay on the website. A short costs 0 cents and one
generation, through a free slot or the paid daily cap. Length is
an estimate. AI pictures can fall back to stock footage. A quote
does not promise a finished file. A failure gives the
generation back.

Clip takes one owned upload id. Links stay on the website.
A free account spends one of its 5 clips and 0 cents. Paid
rails name the exact hold and count no generation. A failure
gives the hold or free generation back. The CLI can stream a
local video first.

Clone takes one owned finished video id and one saved
character id. Saved element ids can ride too. MCP never takes
a link, path, or file data. New sources and links stay on the
website. Clone is paid and counts one generation. A quote
prepares no media. Its signed plan hash binds the source file,
character pictures, elements, verdicts, model, words, and
media slots. Text only models refuse because they cannot send
the source or character. Balance and ceiling checks run
before media preparation. Auto reload never fires. A capped
reference is really trimmed to the quoted seconds. Settlement
never passes the quoted debit. Failure and partial paths
restore each rail once.

Limits are 120 calls a minute per key. Create pace and jobs in
flight match the website.

Handshake revisions are `2025-03-26`, `2025-06-18`, and
`2025-11-25`. Methods are `initialize`, `ping`, `tools/list`, and
`tools/call`. Notifications return 202. Send one JSON-RPC object per
POST. GET and DELETE return 405. Every message needs auth. The
2026-07-28 revision is not claimed.

## Client setup, truthfully

Most clients use `Authorization: Bearer <key>`. ChatGPT uses
OAuth 2.1 sign in.

### Claude (claude.ai custom connector)

Add `https://moonfactory.app/mcp` with no sign in. Add an
`authorization` header with `Bearer mf_live_...`. On Team and
Enterprise, an Owner adds it. Use a shared account key on purpose.

### Claude Code

```bash
export MOONFACTORY_API_KEY=mf_live_...
claude mcp add --transport http moonfactory https://moonfactory.app/mcp \
  --header "Authorization: Bearer $MOONFACTORY_API_KEY"
```

In a committed `.mcp.json`, keep the key out of the file:

```json
{
  "mcpServers": {
    "moonfactory": {
      "type": "http",
      "url": "https://moonfactory.app/mcp",
      "headers": {"Authorization": "Bearer ${MOONFACTORY_API_KEY}"}
    }
  }
}
```

### Codex

Codex reads `~/.codex/config.toml`. `bearer_token_env_var` names a
variable holding the raw key.

```bash
export MOONFACTORY_API_KEY=mf_live_...
```

```toml
[mcp_servers.moonfactory]
url = "https://moonfactory.app/mcp"
bearer_token_env_var = "MOONFACTORY_API_KEY"
```

### Cursor

Use `.cursor/mcp.json` or `~/.cursor/mcp.json`. Cursor uses
`${env:NAME}`.

```json
{
  "mcpServers": {
    "moonfactory": {
      "url": "https://moonfactory.app/mcp",
      "headers": {"Authorization": "Bearer ${env:MOONFACTORY_API_KEY}"}
    }
  }
}
```

### ChatGPT

Add `https://moonfactory.app/mcp` as a custom MCP server. Pick
OAuth. Sign in to Moonfactory and approve the connection.

Access lasts 30 days. Revoke it in API settings. Creates still
need a fresh quote and your approval in chat.

## CLI

`cli/moonfactory.py` uses the standard library, key, endpoint, and
approval rules.

```bash
export MOONFACTORY_API_KEY=mf_live_...
python3 cli/moonfactory.py models --kind video --query seedance
python3 cli/moonfactory.py balance
python3 cli/moonfactory.py characters
python3 cli/moonfactory.py character quote --name Mia --image-job JOB_ID
python3 cli/moonfactory.py character create --name Mia --image-job JOB_ID
python3 cli/moonfactory.py character create --name Mia --photo one.jpg --photo two.jpg
python3 cli/moonfactory.py character update CHARACTER_ID --description "Red coat"
python3 cli/moonfactory.py character element CHARACTER_ID --kind outfit --name "Red coat"
python3 cli/moonfactory.py quote video --request '{"model":"seedance","prompt":"A paper boat crosses a pond at dawn","duration_seconds":5,"resolution":"720p"}'
python3 cli/moonfactory.py create video --request-file job.json
python3 cli/moonfactory.py job JOB_ID --download clip.mp4
python3 cli/moonfactory.py workflows plan ad --subject "a steel bottle"
python3 cli/moonfactory.py workflows run ad --subject "a steel bottle"
python3 cli/moonfactory.py plan scenes --brief "A bottle fills at a spring. A hiker drinks at the summit."
python3 cli/moonfactory.py plan reference --input-file shots.json
python3 cli/moonfactory.py plan explainer --template explainer --fields '{"headline":"Why it works","points":["Fast","Simple"]}'
python3 cli/moonfactory.py plan reverse-prompt --description "A red boat at dawn" --quote
python3 cli/moonfactory.py factory find --input '{"candidates":[{"url":"https://www.tiktok.com/@c/video/1","views":2400000,"creator_baseline_views":120000}]}'
python3 cli/moonfactory.py factory judge --verdict yes --why "the tour format hooks fast" --input '{"candidate":{"url":"https://www.tiktok.com/@c/video/1"}}'
python3 cli/moonfactory.py factory script --input '{"idea":{"title":"Tiny home tour","hook":"Cheaper than a car","points":["Sleeps four"]}}'
python3 cli/moonfactory.py factory post --job-id JOB_ID --platforms tiktok,youtube --caption "New tour is up"
python3 cli/moonfactory.py template quote --template explainer --fields '{"headline":"Why it works","points":["Fast","Simple"],"aspect_ratio":"16:9","sfx":"subtle"}'
python3 cli/moonfactory.py template render --template explainer --fields-file fields.json
python3 cli/moonfactory.py template render --template captions --file clip.mp4 --fields '{"caption":"Watch this"}'
python3 cli/moonfactory.py assembly quote JOB_ID JOB_ID
python3 cli/moonfactory.py assembly create JOB_ID JOB_ID
python3 cli/moonfactory.py short options
python3 cli/moonfactory.py short quote --script-file script.txt
python3 cli/moonfactory.py short create --input-file short.json
python3 cli/moonfactory.py clip options
python3 cli/moonfactory.py clip quote --file long-video.mp4
python3 cli/moonfactory.py clip create --upload-id UPLOAD_ID
python3 cli/moonfactory.py clone quote --source-job-id JOB_ID --character-id CHARACTER_ID
python3 cli/moonfactory.py clone create --source-job-id JOB_ID --character-id CHARACTER_ID --model seedance
```

`plan` charges and creates nothing. There is no batch run. Beats
and shots can use `--input` or `--input-file` JSON. Flags overlay
the file.

Template renders use the text and upload templates above. Use
`--file` or `--upload-id`. A render costs 0 balance cents and one generation.
Explainer, diagram, kinetic, and stickman fields can take `sfx` as
`off`, `subtle`, or `bold`. Explainers can take `"voice": true`.
The quote is still 0 cents and one generation. Its length is an
estimate until each scene voice is measured. A failure gives the
generation back.

Creates quote first and print exact cents. Terminals ask first.
Scripts need `--yes` and `--max-cents`. Reuse an idempotency key
only for the same request. `MOONFACTORY_BASE_URL` sets the base.

A character, Clip, or template quote that uploads first can take
`--idempotency-key`. Reuse it only with the same files in the same
order. The same key may ride the create that follows.

The video factory (discovery, corpus, scripting, production
plans on Moonfactory's own lanes, and post drafts) is
documented in `docs/video-factory.md`. Its tools charge
nothing; generation still runs one approved job at a time
through the tools above, and post drafts publish nothing
until a posting route is connected and a draft is approved.
