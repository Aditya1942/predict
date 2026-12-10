import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import type { PaperAccountsParams, PredictionsParams } from './types'

/** Query keys. Invalidate `['matches']` / `['predictions']` prefixes after a run or a sync. */
export const queryKeys = {
  matches: (from: string, to: string, competition?: string) => ['matches', from, to, competition ?? null] as const,
  competitions: ['competitions'] as const,
  predictions: (params: object) => ['predictions', 'list', params] as const,
  prediction: (id: number | string) => ['predictions', 'one', String(id)] as const,
  teamPredictions: (name: string) => ['predictions', 'team', name] as const,
  paperAccounts: (params: object) => ['paper', 'accounts', params] as const,
  paperAccount: (id: number | string) => ['paper', 'account', String(id)] as const,
  paperMissed: (days: number) => ['paper', 'missed', days] as const,
}

export function useMatches(from: string, to: string, competition?: string) {
  return useQuery({
    queryKey: queryKeys.matches(from, to, competition),
    queryFn: () => api.matches({ from, to, competition }),
    placeholderData: keepPreviousData,
  })
}

export function useCompetitions() {
  return useQuery({ queryKey: queryKeys.competitions, queryFn: api.competitions, staleTime: Infinity })
}

export function usePredictions(params: PredictionsParams) {
  return useQuery({
    queryKey: queryKeys.predictions(params),
    queryFn: () => api.predictions(params),
    placeholderData: keepPreviousData,
  })
}

export function usePrediction(id: number | string | undefined) {
  return useQuery({
    queryKey: queryKeys.prediction(id ?? ''),
    queryFn: () => api.prediction(id!),
    enabled: id !== undefined && id !== '',
    staleTime: Infinity, // a saved Prediction never changes
  })
}

export function useTeamPredictions(name: string | undefined) {
  return useQuery({
    queryKey: queryKeys.teamPredictions(name ?? ''),
    queryFn: () => api.teamPredictions(name!),
    enabled: !!name,
  })
}

export function usePaperAccounts(params: PaperAccountsParams) {
  return useQuery({
    queryKey: queryKeys.paperAccounts(params),
    queryFn: () => api.paperAccounts(params),
    placeholderData: keepPreviousData,
  })
}

export function usePaperAccount(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.paperAccount(id ?? ''),
    queryFn: () => api.paperAccount(id!),
    enabled: !!id,
  })
}

export function usePaperMissed(days = 7) {
  return useQuery({
    queryKey: queryKeys.paperMissed(days),
    queryFn: () => api.paperMissed(days),
  })
}

export function useSyncMatches() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.syncMatches,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['matches'] }),
  })
}
