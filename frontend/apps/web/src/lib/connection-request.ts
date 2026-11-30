import type { ConnectionRequest } from '@/client/types.gen';

/** What an assistant sends to `/oauth/authorize`; nothing else is carried on. */
const FIELDS = [
  'response_type',
  'client_id',
  'redirect_uri',
  'code_challenge',
  'code_challenge_method',
  'scope',
  'state',
  'resource',
] as const satisfies (keyof ConnectionRequest)[];

type SearchParams = Record<string, string | string[] | undefined>;

/** An assistant's request to connect, from the address of the connect page. */
export const connectionRequest = (params: SearchParams): ConnectionRequest => {
  const request: ConnectionRequest = {};
  for (const field of FIELDS) {
    const value = params[field];
    if (typeof value === 'string' && value) request[field] = value;
  }
  return request;
};

/** The request as a query string, as it travels in the connect page's address. */
export const connectionQuery = (request: ConnectionRequest): string => {
  const query = new URLSearchParams();
  for (const field of FIELDS) {
    const value = request[field];
    if (value) query.set(field, value);
  }
  return query.toString();
};
