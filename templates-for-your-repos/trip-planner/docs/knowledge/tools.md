# Tools

## Browser and sign-ins

The `playwright` MCP server drives this space's own Chromium over DevTools on loopback; the browser
starts on the first call and closes after a while unused, keeping its profile. Sites that need an
account are signed in once by a traveller over VNC; the agent never types credentials. Documents and
sheets go through the claude.ai connectors rather than a browser sign-in.

*Status: <verified date, once you have used it>*
