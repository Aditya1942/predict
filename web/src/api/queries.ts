import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import type { PredictionsParams } from './types'

/** Query keys. Invalidate `['matches']` / `['predictions']` prefixes after a run or a sync. */
export const queryKeys = {
  matches: (from: string, to: string, competition?: string) => ['matches', from, to, competition ?? null] as const,
  competitions: ['competitions'] as const,
  predictions: (params: object) => ['predictions', 'list', params] as const,
  prediction: (id: number | string) => ['predictions', 'one', String(id)] as const,
  teamPredictions: (name: string) => ['predictions', 'team', name] as const,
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

export function useSyncMatches() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.syncMatches,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['matches'] }),
  })
}
