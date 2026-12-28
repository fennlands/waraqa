# Waraqa · ورقة

Your own papers, made from sources you choose.

Make a daily, a weekly, a monthly, or all of them. Waraqa collects the news, picks the best stories,
fetches the articles in full, and lays them out as a paper with a cover, a contents page and an In Brief
page. Each issue is an EPUB, ready on your reader when you want it.

<p>
<img src="docs/cover.jpg" width="32%" alt="Sample cover">
<img src="docs/article.png" width="32%" alt="Sample article">
<img src="docs/cover-arabic.jpg" width="32%" alt="Sample cover in Arabic">
</p>

*Waraqa* is Arabic for paper.

> **This is an early, personal project.** I built it for myself and I'm sharing it for anyone
> interested. It may break, and I can't promise support.

## Install

You need a NAS, home server, Raspberry Pi or computer (64-bit) that runs [Docker](https://docs.docker.com/get-docker/).

### On a NAS or home server

1. Copy the text of [`docker-compose.yml`](docker-compose.yml).
2. Paste it into your Docker app and start it:
   - **Portainer:** Stacks → Add stack, name it `waraqa`, paste, deploy.
   - **Your NAS's Docker app:** create a project, paste, start.
3. Open `http://YOUR-SERVER:8423`, with your server's address in place of `YOUR-SERVER`.

### On a Mac, Windows or Linux computer

1. Start Docker Desktop, then open Terminal (PowerShell on Windows).
2. Run these one at a time. On Windows, type `curl.exe` instead of `curl`.

   ```
   curl -fL --create-dirs -o waraqa/docker-compose.yml https://raw.githubusercontent.com/fennlands/waraqa/main/docker-compose.yml
   ```
   ```
   cd waraqa
   ```
   ```
   docker compose up -d
   ```

3. Open `http://localhost:8423`. From now on, Waraqa is in Docker Desktop under **Containers**.

The computer has to be awake, with Docker running, to print your papers and send them to your reader. If it
was off or asleep at the time, the paper is printed once it's back. On your reader, use the computer's
IP address instead of `localhost`.

### Then

Press **+** to add your first paper. In **Settings**, check your time zone.

**Keep it on your home network.** Anyone who can open the page can change your papers, so don't open
its port to the internet. You can set a username and password in **Settings**, under **Login**. 

## Make a paper

<img src="docs/home.png" alt="The home page, with a daily, a weekly and a monthly">

Start with a daily, weekly or monthly, then change what you like:

- **Language and name:** English, Arabic or both, with a name in each.
- **Publishing:** every day, on some days of the week, once a month, or every few days, at the time you choose.
- **Sources:** put them in sections of your own. Paste a website's address, or pick from about fifty
  suggestions. Not sure where to start? Press **Fill with examples**.
- **Selection:** let Waraqa choose, choose yourself from a shortlist, or print everything that's new.
- **Reading:** how many minutes an issue should take, and the screen its cover is made for.

The first issue prints on its day. To see one sooner, open the
paper's page and press **Print now**.

## Read

This will work on any reader that opens EPUBs. I suggest [KOReader](https://koreader.rocks).

- **Direct download:** download the issue from the home page.
- **OPDS catalog:** add `http://YOUR-SERVER:8423/opds`.
  If you're reading on KOReader, that's in the search menu, under **OPDS catalog**. If you set a username and password, add it there too.
- **A library app**: such as Kavita or Grimmory. Waraqa can save a copy of each new issue to a folder
  your app watches. Open **Library app** in **Settings**. It shows how to connect the folder.

### Getting around an issue

- On the contents page, tap a title to open the article.
- In an article, tap the section name at the top, or the ■ at the end, to go back to the contents.
- Tap the source name to open the original article online.

## How it picks stories

Each story gets a score from three things, and you decide which count more:

- **Top of their site:** how high the publication put it on its own front page or feed.
- **Widely covered:** how many others are writing about it.
- **Recent:** how new it is.

You can also favour topics, and leave out what you don't want, like sport or live updates. An event is
printed once, however many sources cover it.

To see how an issue was made, open it and press **Why these stories?** From there, **What was left out**
shows the rest, and the reason for each.

## Full articles and headlines

Some sources print in full. Others start as headlines, because not every publisher allows full copies.
You can change that for each one.

Some sites refuse apps like this one. Waraqa then prints their headlines, through Google News.

## Readeck

If you save articles in [Readeck](https://readeck.org), connect it in **Settings**. You can print what you
saved as a paper of its own, with a section for each of your labels, or add it as a source to any other paper.
Waraqa only reads from it.

## Update

In **Settings**, press **Check for an update**, then **Update now**. Your settings and issues stay.
Some updates have to be installed from Docker instead; the page tells you when, and how.

## If something goes wrong

**What was left out** shows which sources couldn't be read.
For anything else, open **Report a problem** at the foot of **Settings** and paste what it shows into a
[new issue](https://github.com/fennlands/waraqa/issues/new/choose).

## Please share Waraqa, not your issues

Your issues contain full articles, which belong to the people who wrote them. They're for your own
reading. If you like a publication, subscribe to it.

---

Want to change the code, or add a language? See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Waraqa is free and open source, © 2026 fennlands, under the [GNU AGPL](LICENSE), version 3 or later.
Use it, change it and share it. If you pass it on, or run a changed version for other people, they must be able
to get your code under the same licence. The papers you print aren't covered by it.
The fonts have their own open licences, in `assets/fonts`.
