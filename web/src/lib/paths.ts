/** Route builders. Always use these rather than hand-building URLs. */
export const paths = {
  matches: () => '/',
  history: () => '/history',
  paper: () => '/paper',
  paperAccount: (id: number | string) => `/paper/${encodeURIComponent(String(id))}`,
  team: (name: string) => `/teams/${encodeURIComponent(name)}`,
  prediction: (id: number | string) => `/predictions/${encodeURIComponent(String(id))}`,
}
