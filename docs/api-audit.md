# YouTube API Services: Audit and Quota Extension Form (answers)

Form: https://support.google.com/youtube/contact/yt_api_form
Submit from the Google account that owns the Cloud project "moneyplotted".
Fill the bracketed parts yourself. Never paste secrets (client secret, tokens) into the form.

## Organization / contact
- Organization name: Money, Plotted (individual creator)
- Website: [the home page URL entered in Google Auth Platform > Branding]
- Contact name / email: [your name] / [your email]

## API client
- API client name: Money, Plotted publishing tool
- Google Cloud project number: [Cloud Console > project "moneyplotted" > Dashboard > Project number]
- Link to API client: Not publicly accessible. It is a private, server-side tool (scheduled jobs) used only by the channel owner for one channel.
- Privacy policy: [home page URL]/privacy.html
- Terms of service: [home page URL]/terms.html
- YouTube channel: https://www.youtube.com/channel/UC8ayI0fgHf2BzDtD1aenLdA (@MoneyPlottedTV)
- Number of users: 1 (the channel owner). No third-party users; no other channels are authorized.

## Use case (paste into the description field)
Money, Plotted is a personal-finance education channel. I produce data-driven explainer videos
(charts built from public data such as FRED and official government sources) and use a private,
server-side tool to publish them to my own channel. The tool is used only by me, only for my own
channel, and is not offered to anyone else.

The tool uses the YouTube Data API v3 to:
- upload my finished videos to my channel (videos.insert) with title, description, tags and
  captions (captions.insert) and set the custom thumbnail (thumbnails.set);
- schedule publication at a chosen time using status.publishAt;
- add my videos to my own channel's playlists (playlists.list/insert, playlistItems.insert);
- post one comment from my channel on my own video after it is public (commentThreads.insert),
  usually the list of sources; it never comments on other channels' videos;
- read comments on my own videos (commentThreads.list) and post a reply that I approved one by one
  (comments.insert);
- read my channel's basic info and video status (channels.list, videos.list).

It uses the YouTube Analytics API (yt-analytics.readonly) to read my own channel's reports
(views, watch time, retention, traffic sources) to decide which topics and formats to make next.

With an API key it reads public data (channels.list, playlistItems.list, videos.list) for about 20
finance channels once a week, to see which topics get above-average views. Only aggregate numbers are
used for my own planning; nothing is displayed or published. Rows that are not refreshed within 30
days are deleted automatically.

The main reason for this request: my project is unverified, so videos uploaded through the API are
locked to private. I am requesting the audit so that videos.insert uploads can be scheduled with
status.publishAt instead of being set public by hand in YouTube Studio. The default quota of 10,000
units per day is sufficient; I am not asking for more quota.

## Data handling
- OAuth scopes: youtube.upload, youtube.force-ssl, yt-analytics.readonly. Only my own account is
  authorized. The refresh token is stored as an encrypted repository secret, never in source code.
- Stored data: my own videos' metadata and analytics summaries, comments on my own videos, and weekly
  public statistics of other channels' videos (deleted if not refreshed within 30 days).
- Comments on my videos may be sorted and a reply drafted with an AI model (Anthropic Claude API); this
  is disclosed in the privacy policy. A reply is posted only after I approve that specific reply.
- Nothing is sold or shared with third parties. Access can be revoked at
  https://myaccount.google.com/permissions; stored tokens and summaries are deleted within 30 days.

## Quota
- Expected use: 1-3 uploads per day (about 2,000 units per upload incl. thumbnail, captions,
  playlist) plus small read calls: under 10,000 units per day.
- Additional quota requested: none.

## If Google asks for a screencast
Record the phone screen: Google account > Security > Third-party connections > the app (shows the
granted scopes), then YouTube Studio > Content (videos uploaded by the tool), then one video's
details. Tell Claude when the request arrives; the answer email will be prepared.
