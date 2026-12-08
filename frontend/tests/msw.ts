import { setupServer } from 'msw/node';

/** The mocked API; each test adds its handlers with `server.use(...)`. */
export const server = setupServer();
