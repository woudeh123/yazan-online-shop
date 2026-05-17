export const environment = {
  production: false,
  apiUrl: 'http://127.0.0.1:3000',
  cognitoUserPoolId: 'eu-central-1_PLACEHOLDER',
  cognitoClientId: 'PLACEHOLDER',
  cognitoRegion: 'eu-central-1',
  paypalClientId: 'AZqbPUHWVtvo6o_W9Cm7D8UkkrR4_obBb2KtaY3wS6OxJcBGbLPKcR5mlVYNg67LGdZmLDoA42GQ0VrK',
  // Leave empty in local dev — AnalyticsService is a no-op when unset.
  // CI injects the real ID from GA4_MEASUREMENT_ID_DEV / _PROD secrets.
  ga4MeasurementId: ''
};
