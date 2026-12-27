// Configure a registered HTTPS origin before building trial or release packages.
const schoolOrigin = ''
const env = wx.getAccountInfoSync().miniProgram.envVersion
const origin = /^https:\/\/[a-zA-Z0-9.-]+(:[0-9]+)?$/.test(schoolOrigin)
  ? schoolOrigin
  : env === 'develop' ? 'http://127.0.0.1:8000' : ''
App({ globalData: { baseURL: origin ? origin + '/api/v1' : '' } })
