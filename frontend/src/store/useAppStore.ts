import { create } from 'zustand'

interface AppState {
  fileName: string | null
  csvText: string | null
  rowCount: number
  setUpload: (fileName: string, csvText: string) => void
  reset: () => void
}

export const useAppStore = create<AppState>((set) => ({
  fileName: null,
  csvText: null,
  rowCount: 0,
  setUpload: (fileName, csvText) =>
    set({
      fileName,
      csvText,
      rowCount: csvText.split(/\r?\n/).filter((line) => line.trim().length > 0).length,
    }),
  reset: () => set({ fileName: null, csvText: null, rowCount: 0 }),
}))
