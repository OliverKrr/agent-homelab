# Tools

## Browser and sign-ins

The `playwright` MCP server drives this space's own Chromium over DevTools on loopback; the browser
starts on the first call and closes after a while unused, keeping its profile. Sites that need an
account are signed in once by the owner over VNC; the agent never types credentials.

*Status: <verified date, once you have used it>*
