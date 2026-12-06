// Felixa Phantom: lets the browser offer to install the app from the sign-in and opening pages, before anyone is signed in.
// It is served at /pwa.js, outside the sign-in, like /sw.js. Inside the workspace app.js does the same and adds the Install button.
if ('serviceWorker' in navigator && (location.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(location.hostname))) navigator.serviceWorker.register('/sw.js').catch(() => {});
