import { create } from 'zustand';

export const useDocumentStore = create((set) => ({
  currentDocument: null,
  sections: [],
  outline: [],
  phase: 'idle',
  progress: 0,
  pendingApproval: null,

  setCurrentDocument: (doc) => set({ currentDocument: doc }),

  addSection: (section) => set((state) => ({
    sections: [...state.sections, section]
  })),

  setSections: (sections) => set({ sections }),

  updateSection: (sectionId, updates) => set((state) => ({
    sections: state.sections.map(s =>
      s.section_id === sectionId ? { ...s, ...updates } : s
    )
  })),

  setOutline: (outline) => set({ outline }),
  
  setPendingApproval: (pendingApproval) => set({ pendingApproval }),

  setPhase: (phase) => set({ phase }),

  setProgress: (progress) => set({ progress }),

  reset: () => set({
    currentDocument: null,
    sections: [],
    outline: [],
    phase: 'idle',
    progress: 0,
    pendingApproval: null
  })
}));
