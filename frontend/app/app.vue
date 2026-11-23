<script setup lang="ts">
// Подтверждение прав на сайт в Яндекс Вебмастере и Google Search Console
const { yandexVerification, googleVerification } = useRuntimeConfig().public
useHead({
  meta: [
    ...(yandexVerification ? [{ name: 'yandex-verification', content: yandexVerification }] : []),
    ...(googleVerification ? [{ name: 'google-site-verification', content: googleVerification }] : []),
  ],
})
</script>

<template>
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>
