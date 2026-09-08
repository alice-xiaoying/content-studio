import { ref, computed } from 'vue'

const MAX_HISTORY = 50

/**
 * Record-based undo/redo stack.
 *
 *   const history = useHistory()
 *   history.record(currentValue)      // save snapshot
 *   history.undo()      // returns previous snapshot (or null)
 *   history.redo()      // returns next snapshot (or null)
 */
export function useHistory() {
  const undoStack = ref([])
  const redoStack = ref([])

  const canUndo = computed(() => undoStack.value.length > 0)
  const canRedo = computed(() => redoStack.value.length > 0)

  function record(snapshot) {
    undoStack.value.push(snapshot)
    if (undoStack.value.length > MAX_HISTORY) {
      undoStack.value.shift()
    }
    redoStack.value = []
  }

  function undo() {
    if (!canUndo.value) return null
    return undoStack.value.pop()
  }

  function redo() {
    if (!canRedo.value) return null
    return redoStack.value.pop()
  }

  return { record, undo, redo, canUndo, canRedo }
}
