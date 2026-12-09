/** Route builders. Always use these rather than hand-building URLs. */
export const paths = {
  matches: () => '/',
  history: () => '/history',
  team: (name: string) => `/teams/${encodeURIComponent(name)}`,
  prediction: (id: number | string) => `/predictions/${encodeURIComponent(String(id))}`,
}
