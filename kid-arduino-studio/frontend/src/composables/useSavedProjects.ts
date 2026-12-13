/**
 * Composable for managing user saved projects strictly through authenticated backend APIs.
 * Shared browser localStorage caching of projects is intentionally disabled to guarantee
 * strict student & institution isolation on shared classroom computers.
 */

import { ref, type Ref } from 'vue';
import type { SavedProjectEntry, ProjeTasarimi } from '../types/project';
import { api } from '../api/client';

export function useSavedProjects(
  currentProject: Ref<ProjeTasarimi>,
  currentProjectId: Ref<string | null>,
  currentPromptText: Ref<string>,
  currentStep: Ref<number>,
  isProjectsOpen: Ref<boolean>
) {
  const savedProjects = ref<SavedProjectEntry[]>([]);

  async function fetchSavedProjects() {
    try {
      const data = await api.getSavedProjects();
      savedProjects.value = data.filter((p) => !p.is_preset);
    } catch {
      savedProjects.value = [];
    }
  }

  async function saveCurrentProjectToHistory(
    promptStr?: string,
    badgeStr = 'AI Tasarımım ✨',
    statusStr?: string
  ) {
    if (!currentProject.value.netlist || currentProject.value.netlist.components.length === 0) {
      return null;
    }
    const finalPrompt = promptStr || currentPromptText.value || currentProject.value.proje_adi;
    try {
      const savedEntry = await api.saveProject({
        id: currentProjectId.value || undefined,
        prompt: finalPrompt,
        badge: badgeStr,
        status: statusStr,
        project: currentProject.value,
      });
      currentProjectId.value = savedEntry.id;
      await fetchSavedProjects();
      return savedEntry;
    } catch {
      return null;
    }
  }

  async function handleDeleteSavedProject(projectId: string) {
    try {
      await api.deleteProject(projectId);
      savedProjects.value = savedProjects.value.filter((p) => p.id !== projectId);
      if (currentProjectId.value === projectId) {
        currentProjectId.value = '';
      }
    } catch {
      // ignore
    }
  }

  function handleSelectSavedProject(payload: { entry: SavedProjectEntry; targetStep: number }) {
    currentProject.value = JSON.parse(JSON.stringify(payload.entry.project));
    currentProjectId.value = payload.entry.id;
    currentPromptText.value = payload.entry.prompt || payload.entry.project.proje_adi;
    isProjectsOpen.value = false;
    currentStep.value = payload.targetStep;
  }

  return {
    savedProjects,
    fetchSavedProjects,
    saveCurrentProjectToHistory,
    handleDeleteSavedProject,
    handleSelectSavedProject,
  };
}
