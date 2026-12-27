<h1 align="center">
  <b>Save restricted Content Safe Bot master-V4 branch</b> | Summer Release V2
</h1>


Contact: [Telegram](https://t.me/safe_repo_bot)

---

## ABOUT THIS BRANCH
This branch is purely based on `Pyrogram V2` with more stability and this only applicable when you want your subscriber to use bot without login also in other words you dont want to force login even for public channels

---
## Commands

- **`start`**: Launch the application.
- **`myplan`**: View your personalized plan.
- **`add`**: Add a new item or entry.
- **`rem`**: Remove an existing item.
- **`gcast`**: Broadcast a message or notification.
- **`stats`**: Display statistics and insights.
- **`speedtest`**: Run a network speed test.
- **`settings`**: Access and modify your settings.
- **`stream`**: Media sent directly to the bot is streamed automatically. The bot replies with the media, a generated thumbnail, the media name/details, a “Click to watch online” link, and a colorful “Made By Radhey❤️😍💕” footer. You can also reply to a media message or send a Telegram link with `/stream` to get the same treatment. Videos use one HLS rendition at the source resolution; compatible H.264/AAC video is remuxed without changing its quality, and the Telegram original is not modified. Audio, images, and files are also supported.
- **`batch`**: Send the first and last links for any number of consecutive messages. Choose `Y` to send all items to a destination chat or `N` to use the configured default. Telegram FloodWaits and the built-in pause between messages still apply.

## Features:

- Able to extarct the content the from private or public entities/channels/group
- direct rename and forward to channel/group/users
- Custome caption/thumbnail
- auto default thumbnail removal from videos
- Deleting/Replacing words from file name and caption
- Easy to use and deploy
- auto pin messages(if they are pinned)
- login via phone number
- Live animated rainbow progress bar with elapsed/remaining time, current stage, errors, and a “Made By Radhey❤️😍💕” footer.
- Auto web player for media sent directly to the bot, plus `/stream` for links; generated thumbnails, media name/details in the reply, single-rendition source-resolution video streaming, all common media types, and speed control up to 4x

## Deploying Guide - [SAFE REPO](https://t.me/safe_repo)

### How to get required vars
 
- API_ID and API_HASH from [telegram.org](https://my.telegram.org/auth)
- BOT_TOKEN: @Botfather on telegram
- OWNER_ID : Go to @missrose_bot on telegram and send `/info` to know your ID
- CHANNEL_ID : This will be used as Force Subscribe channel
- LOG_GROUP: Create a Group or Channel add you bot there and forward any message of that channel/group to @userinfobot to know the ID of you channel/group

Data (premium plans, users, bot/user login sessions, captions, and preferences) is stored in `data/` instead of MongoDB. Keep this folder on a persistent disk/volume to preserve it across redeploys. Temporary stream media uses the operating system's temporary directory by default, separate from `data/`; set `STREAM_DIR` to override it. Temporary stream links can stop working after a restart/redeploy, and stream files are removed after playback or expiry.
Note : You must make bot admin in both channels

### Deploy on `VPS`

Easy Method:
- Fork repo
- Copy `.env.example` to `.env` and fill the values (or export the same variables in your shell)
- Now run following commands one by one...
```
sudo apt update
sudo apt install ffmpeg git python3-pip
git clone your_repo_link
cd you_repo_name
pip3 install -r requirements.txt
./start.sh
```

`start.sh` runs the Flask web/player server and the bot together. Set `STREAM_PUBLIC_URL` to your public HTTPS URL (or put a reverse proxy in front of port 8080) so generated links open outside the server; without it, links use `http://localhost:8080`.
If Telegram returns a flood wait at startup, the bot waits the duration required by Telegram and retries authorization instead of exiting into a restart loop. Avoid manually restarting during the wait.
Set `LOG_GROUP` to the Telegram log group ID and allow the bot to post there. The bot reports when it is ready, user commands and login outcomes (name, username, and Telegram ID), FloodWait notices/wait expiry/recovery, and unhandled Pyrogram and stream errors. Repeated issues are counted by UTC day, source, and error type; a daily summary includes occurrence counts and FloodWait duration/recovery totals. Startup recovery is reported after authorization succeeds, since an unauthorized bot cannot message the log group. Phone numbers, OTPs, passwords, session strings, and message contents are not included.

- if you want bot to be running in background then enter `screen -S safe_repo_bot` before `python3 -m safe_repo` 
- after `python3 -m safe_repo`, click `ctrl+A`, `ctrl+D`
- if you want to stop bot, then enter `screen -r safe_repo_bot` and to kill screen enter `screen -S safe_repo_bot -X quit`.


## Deploy your bot on `heroku`
- Star the repo, and fork it in desktop mode
- Click on  [![Deploy](https://www.herokucdn.com/deploy/button.svg)](https://heroku.com/deploy)
- Fill your values and click deploy ✅

## Deploy on Render
- Fork and star the repo
- edit `config.py` same as guided for VPS deployment (you can edit on render also by filling enviroment variables)
- Go to render.com and singup/signin
- create new web service and select free plan
- connect github and your repository
- Click Deploy
- Done ✅


## Deploy on Railway
- Fork/star the repo, create a Railway project, and deploy from GitHub.
- Railway can use the root Dockerfile at the repo root. If the build still shows Railpack, set Builder to Dockerfile or set Root Directory to `Save-Restricted-Content-Safe-Bot-4` (it also has a Dockerfile).
- Railway detects the Dockerfile (Python 3.11, ffmpeg, and the bot startup script).
- Add these variables in Railway: `API_ID`, `API_HASH`, `BOT_TOKEN` are required. Optional: `OWNER_ID`, `CHANNEL_ID`, `LOG_GROUP`, `DEFAULT_SESSION`, `STREAM_PUBLIC_URL`, `STREAM_TTL`, `STREAM_DIR`.
- Set `STREAM_PUBLIC_URL` to the Railway service URL (for example `https://your-service.up.railway.app`) so direct-media and `/stream` links return usable public URLs. If it is unset, links point to localhost.
- Optional: mount a volume at `/app/data` if you want premium plans, users, login session strings, captions, preferences, and daily error-summary history to survive redeploys. The bot runs without a volume, but this app data is lost on redeploy. Stream media is temporary and defaults outside `/app/data` to reduce persistent-volume usage; it may be lost on restart. Set `STREAM_DIR` only if you want a different temporary-media directory.
- Deploy. The startup script runs a small Flask health/player server on `$PORT` (default 8080) and the bot in the foreground.
- Direct-media and `/stream` links are unguessable tokens and expire after 1 hour by default (`STREAM_TTL` in seconds). After a video or audio finishes playing, its link stops working and its temporary files are removed after a short grace period. A cleanup worker also removes expired and stale stream files every 5 minutes. The Telegram original is not modified; only the local temporary copy is removed. Links are not password-protected, so share them only as desired.
- Do not commit `.env` or `*.session` files; `.env` is local-only and gitignored.
- If you use a volume and already have `data/*.json` locally, upload those files so premium plans, users, and login sessions carry over.

## Deploy on Koyeb

- Fork and star the repo
- edit `config.py` same as guided for VPS deployment (you can edit on koyeb also by filling enviroment variables)
- Go to koyeb.com and singup/signin
- create new web service make sure you must choose build type `Dokerfile` because in Koyeb as a default it is checked to `buildpacks` so you have to change that.
- connect github and your repository
- Click Deploy
- Done ✅

## Terms of USE / Modification 
Visit [Terms](https://github.com/safe-repo/Save-Restricted-Content-Safe-Bot/blob/master/TERMS_OF_USE.md) and accept the guidelines.

# Updates
## Update: 16 Aug 2024

- Added `/logout` command to delete the session files from local storage
- Fixed premium membership auto expiration (after subscription ends).
 
## Update: 7 JULY 2024

- Added `/login` method via phone number
- Added auto pinning of messages
- fixed float division by zero
- Session saving permanently
- Fixed old bugs
- Added /add and /remove along with parameters of `user_id` and `time` for the period of premium subscription.
- All old features along with `button` handler

## Important Note

**Note**: Changing the terms and commands doesn't magically make you a developer. Real development involves understanding the code, writing new functionalities, and debugging issues, not just renaming things. If only it were that easy!

## Contributers
My group members contact... Join @safe_repo to know them.

Thanks!
