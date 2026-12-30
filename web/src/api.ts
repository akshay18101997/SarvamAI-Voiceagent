/** An answer from the backend that isn't the one we asked for. */
export class Refused extends Error {
  constructor(
    readonly status: number,
    detail: string,
    readonly fields: string[] = [],
  ) {
    super(detail);
  }
}

export async function ask<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  if (response.ok) return (await response.json()) as T;
  const { detail, fields } = (await response.json().catch(() => ({}))) as {
    detail?: string;
    fields?: string[];
  };
  throw new Refused(response.status, detail ?? "", fields);
}
