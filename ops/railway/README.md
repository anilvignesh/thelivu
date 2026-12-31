# Moving off railway.toml (cutoff 2027-01-01)

Railway stops reading `railway.toml` on 2027-01-01 (moved from 2026-12-01):
https://docs.railway.com/config-as-code. Its replacement is `.railway/railway.ts`:
https://docs.railway.com/infrastructure-as-code

`.railway/railway.ts` carries the same three settings for `thelivu` and `thelivu-agent`: builder NIXPACKS, start
`python run.py`, restart ALWAYS. Railway does not read it on a push or a deploy, so merging it changes no settings.
It takes effect only through `railway config apply`.

It leaves variables alone (`variables: { managed: false }`). The October draft listed every variable by name, and
any variable added since then could have been deleted when it was applied.

## If nothing is applied before the cutoff

Running services keep running. The next deploy uses what is saved on each service, plus the repo:
- Start command: none is saved on either service (checked 2026-12-29). `Procfile` gives the same `python run.py`. Both services
  also had a `NIXPACKS_START_CMD` variable in October; its value was not checked.
- Builder and restart policy: whatever is saved on the service, not checked. Railway's defaults are Railpack and
  "on failure", not Nixpacks and "always".

## Steps

**Order after the cutoff: apply first, merge second.** `apply` works from any checkout that has `.railway/railway.ts`, so
run it from the PR branch before merging. Every push to `main`, and every variable change, deploys both services; one
that lands after the cutoff and before `apply` uses whatever is saved on the services. The leftover `railway.toml` is
ignored after the cutoff and does not block `plan`.

Use an up-to-date Railway CLI, logged in and linked to `brave-determination`. Pick a quiet moment: Railway's docs do not
say whether `apply` redeploys, but a report on its SDK says it does, so expect both services to restart.

1. In the repo root: `npm install --no-save railway@3.26.0` (do not commit a root `package.json`; the builder could
   then treat this as a Node app)
2. `railway config plan`. Expect only builder, start command and restart policy on the two services. STOP if it lists
   any deletion, any variable, or any change to Postgres or a volume. If it stops because a service is still managed
   by `railway.toml`, run `railway config migrate cutover` (it does not deploy) and plan again.
3. `railway config apply`
4. Check that the next deploy of each service shows Nixpacks, `python run.py` and restart Always, that
   https://thelivu.up.railway.app loads, and that the Telegram bot answers.
5. Only then delete `railway.toml` in its own commit.

## Without the laptop

In the Railway dashboard, open each service's Settings and set start command `python run.py`, restart policy Always, and
builder Nixpacks if it is offered (it may not be; Railpack is the default). Fields that come from `railway.toml` may be
locked until the cutoff. Then press Deploy. Not tested.

Do not run `railway config init`: it writes a generic template that would add a service called `web`.
