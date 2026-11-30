const localDevOrigin = 'http://localhost:4200';
const appOrigin = 'http://localhost:4280';

module.exports = {
  '/api/**': {
    target: 'http://127.0.0.1:4280',
    configure(proxy) {
      proxy.on('proxyReq', (request, source) => {
        if (source.headers.origin === localDevOrigin) {
          request.setHeader('Origin', appOrigin);
        }
      });
    },
  },
};
