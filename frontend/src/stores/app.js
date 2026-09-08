import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useAppStore = defineStore('app', () => {
  const currentArticleId = ref(null)
  const globalTags = ref([])
  const recentImages = ref([])

  function setCurrentArticle(id) {
    currentArticleId.value = id
  }

  function setGlobalTags(tags) {
    globalTags.value = tags
  }

  return { currentArticleId, globalTags, recentImages, setCurrentArticle, setGlobalTags }
})
