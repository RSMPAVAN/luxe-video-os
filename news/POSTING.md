# What YouTube and Instagram need before the app may post by itself

Read on official pages on 24 December 2026. Nothing was registered. These rules change often: read the linked pages again on the day you set it up.

## Short answer

| | YouTube | Instagram |
|---|---|---|
| Costs money | No | No |
| Needs a review by the company | **No, not any more**, for your own channel | No, if the app only posts to your own account |
| What you must do | One free Google Cloud project and one login | A professional account, a free Meta app and one login |
| Our limit per day | 100 uploads | 100 posts in 24 hours |
| Extra work for us | None | Each picture or video needs a public web address while Instagram fetches it |

## YouTube

- **The old rule is gone.** Our design says that videos from a new, unreviewed app stay private until Google reviews it. YouTube ended that rule on 2 November 2026. Public uploads inside the normal daily limit need no audit.
- If we do not say otherwise, an upload is **public at once**. The app must always say private or a set time.
- An audit is needed only to go above 100 uploads a day.
- Google has a "Personal mode" for an app that only its maker uses: no review, no warning screen, and the login does not run out every seven days. The choice is made once and can not be changed.
  **Check first:** Personal mode works only with the Google account that made the project. If the LUXE channel belongs to a Brand Account, it is not written whether this works. Try it with one private video.
- AI label: the upload has a setting, `containsSyntheticMedia`, for realistic AI pictures of people, places or events. The AI anchor needs it.
- Community posts (pictures) can not be sent through this service as far as the pages show. Picture posts for YouTube are made by hand.

**Your steps, about 20 minutes:** choose the Google account that owns the channel, make a Google Cloud project, switch on "YouTube Data API v3", make a login client in Personal mode, sign in once from the app.

## Instagram

- The account must be a **professional** account (business or creator). Changing to it is free.
- For your own account the basic level, "Standard Access", is enough. App Review and Business Verification are only for apps that serve other people's accounts.
- Permissions: `instagram_business_basic` and `instagram_business_content_publish`, using "Instagram API with Instagram Login". This way needs no Facebook Page.
- A new Meta app starts in "Development mode". Posts made then are seen only by people with a role in the app. It must be switched to "Live". Test with one harmless post and look at it from another account.
- The login lasts 60 days and can be renewed by the app before it ends. If the Mac is off for 60 days, you sign in again.
- Pictures must be **JPEG**. Our posts are PNG, so posting must make a JPEG copy.
- Instagram takes the file from a **public web address**. The Mac has none, so we need a place for the file for a few minutes. That is a new account or service and a choice for you. Until then, post by hand from the release folder.
- If a linked Facebook Page is asked for "Page Publishing Authorization", posting stops until you finish it.

## My recommendation

1. YouTube first. It is simple now and has no review to wait for.
2. Instagram by hand from the release folder until you choose where the files can sit.
3. Nothing goes out without your approval in the website. That does not change.

## Pages read

- https://developers.google.com/youtube/v3/revision_history (entry of 2 November 2026)
- https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- https://developers.google.com/youtube/v3/docs/videos/insert
- https://support.google.com/cloud/answer/13464323 (when verification is not needed)
- https://support.google.com/cloud/answer/15549945 (Personal mode, seven-day limit in testing)
- https://developers.facebook.com/docs/instagram-platform/overview/
- https://developers.facebook.com/docs/instagram-platform/content-publishing/
- https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/business-login
- https://developers.facebook.com/docs/development/build-and-test/app-modes
