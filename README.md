# Cloude TV – IPTV plugin idea (PS3)

A lean, tested IPTV channel list plus the scripts that build it, shared as a starting point for a **TV plugin** for a PS3 media/cloud app.

There is no IPTV app for the PS3 today, so the goal is a small, fast TV section: few channels, only working links, organized by category, easy to browse with the controller.

I built this on a phone (Termux, no PC), with Claude's help. I have only tested it as a plugin for **Movian** on a real PS3 (HEN): the menu loaded and the channels played. I have not written anything for your app, since I don't know its plugin format yet.

## What is in this folder

| File | What it is |
|---|---|
| `montar_iptv.py` | Builds the channel list. Downloads public playlists, sorts channels into categories, tests every link, drops dead and duplicate ones, skips streams marked above 720p, puts Portuguese/Brazilian channels first, and writes `lista_ps3.m3u`. |
| `lista_ps3.m3u` | A sample output (929 channels, 15 categories, with channel logos via `tvg-logo`) so you can test without running anything. |
| `gerar_plugin.py` | Packs the list into a Movian plugin (`cloudetv.zip`), with the list embedded. Optionally takes a URL so the plugin downloads a fresh list on start and falls back to the embedded one when offline. |
| `exemplo-movian/` | The generated Movian plugin (`plugin.json` + `cloudetv.js`), readable in plain JavaScript. A reference for the menu logic. |

## List format

Standard M3U. Each channel is:

```
#EXTINF:-1 tvg-logo="https://.../logo.png" group-title="Infantil",Channel name
https://.../stream.m3u8
```

`group-title` is one of: Ao Vivo, Filmes, Séries, Novelas, Infantil, Esportes, Notícias, Documentários, Música, Comédia, Culinária, Educação, Estilo de Vida, Clássicos, Religião.

## What I would like the plugin to do

1. Home screen with the categories (and channel count per category).
2. Inside a category, a list of channels with the **logo before the name**.
3. Play HLS (`.m3u8`, H.264, up to 720p) with the video player the app already has.
4. Download the list from a fixed URL when it opens, and keep a built-in copy as fallback.

## Questions for you (plugin side)

- What language/format do your plugins use? Is there documentation or a minimal example plugin?
- Can a plugin play a video URL (HLS, `.m3u8`, H.264)? Is there a player or decoder it can use?
- How does a plugin draw its UI (lists, icons, controller navigation)?
- How does a plugin access the network (to download the list from a URL)?
- How is a plugin packaged and installed?

If it is easier, I'm happy to adapt the list, categories, or filters to fit what the plugin can handle.

## Sources and credits

The channel lists come from public, community-maintained projects:

- [iptv-org/iptv](https://github.com/iptv-org/iptv)
- [Free-TV/IPTV](https://github.com/Free-TV/IPTV)

All channels belong to their respective broadcasters. This project only links to free, publicly available streams. It contains no credentials and no paid-service links. Streams go offline over time, so the list needs to be rebuilt now and then.
