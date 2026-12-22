# Moonfactory for Blender

A free add-on that puts Moonfactory inside Blender. It adds a
Moonfactory panel to the sidebar of the 3D Viewport.

## What it does

**Generate from this view** renders your scene camera and
sends the picture to Moonfactory as the first frame of a
video job, with your prompt. Pick any video model from your
account. The finished clip downloads into your save folder.

**Make a 3D model** builds a 3D model from your words. It
quotes the job first, then submits it. The finished GLB
downloads into your save folder and drops into your scene.

Both actions spend from the same Moonfactory balance as the
website. Prices, rules, and refusals match the website. A
model that is not open yet says so in the panel and charges
nothing.

## Install

1. Download `moonfactory_blender.zip` from this folder, or
   from the API docs page at moonfactory.app/api-docs.
2. In Blender, open Edit, then Preferences, then Add-ons.
3. Choose Install and pick the zip. Then tick the box beside
   Moonfactory to enable it.
4. Open the 3D Viewport, press N for the sidebar, and choose
   the Moonfactory tab.

## Set it up

1. Create an API key on moonfactory.app. Open your account
   menu, choose API, and create a key. It shows once, so copy
   it right away.
2. Paste the key into the panel. Pick the folder where
   finished clips and models should land.
3. Press Load my models. The pickers fill with the live
   catalog from your account.

## Notes

- The add-on talks to Moonfactory over the public API with
  your key. Keep the key secret. It carries full account
  power, like the website.
- Jobs are polled every two seconds while the panel watches.
  Pressing Esc stops the watching, never the job. A job you
  stop watching still finishes on Moonfactory and waits in
  your library there.
- Video jobs take a PNG render of the scene camera, so the
  scene needs a camera aimed at the shot.

## Build the zip

After editing the add-on, rebuild the install zip and commit
both the sources and the zip.

```
python3 integrations/blender/build_zip.py
```

## Tests

The API client never imports Blender, so its tests run
anywhere.

```
python3 -m unittest discover -s integrations/blender/tests
```
