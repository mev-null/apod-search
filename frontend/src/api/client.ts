import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

/** Typed client of the API, generated from openapi.json; requests go to the page's origin. */
export const api = createClient<paths>();

export type Picture = components["schemas"]["Picture"];
