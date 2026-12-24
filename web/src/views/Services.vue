<template>
  <div class="services-page">
    <h1>{{ t('services.title') }}</h1>
    <p class="sub">{{ t('services.subtitle') }}</p>

    <div class="guarantee">{{ t('services.guarantee') }}</div>

    <div class="grid">
      <n-card v-for="s in cards" :key="s.key" size="small" :class="{ highlight: s.highlight }">
        <template #header>
          <span class="card-icon">{{ s.icon }}</span>{{ t('services.' + s.key + 'Title') }}
        </template>
        <template #header-extra>
          <n-tag size="small" :type="s.highlight ? 'warning' : 'default'">
            {{ s.highlight ? t('services.preflightPrice') : (s.priceKey ? t('services.' + s.priceKey) : t('services.priceOnRequest')) }}
          </n-tag>
        </template>
        <p class="desc">{{ t('services.' + s.key + 'Desc') }}</p>
      </n-card>
    </div>

    <n-card size="small" class="contact">
      <p><b>{{ t('services.contactLabel') }}</b></p>
      <p>{{ t('services.contact') }}</p>
      <p>
        <n-button text type="primary" tag="a" :href="promoUrl" target="_blank" rel="noopener">
          {{ t('services.onlineDetail') }} ↗
        </n-button>
      </p>
    </n-card>

    <div class="notice">{{ t('services.notice') }}</div>
  </div>
</template>

<script setup>
import { NCard, NTag, NButton } from 'naive-ui'
import { useI18n } from '../i18n.js'

const { t } = useI18n()

// 服务卡片定义：highlight 为当前主推 SKU（送检预测试，唯一公开定价项）
// labpack / integr 为高客单线（面向集成商/硬件小厂/培训机构，区间定价见线下报价单）
const cards = [
  { key: 'preflight', icon: '🎯', highlight: true },
  { key: 'deploy', icon: '🚀' },
  { key: 'enterprise', icon: '🏢' },
  { key: 'custom', icon: '🔧' },
  { key: 'edu', icon: '🎓', priceKey: 'labpackPrice' },
  { key: 'oem', icon: '📦' },
  { key: 'integr', icon: '🔗', priceKey: 'integrPrice' },
]

const promoUrl = 'https://protoforge-sim-spui.zai.site/#services'
</script>

<style scoped>
.services-page {
  max-width: 1000px;
  margin: 0 auto;
  padding: 24px 16px 40px;
}
.services-page h1 {
  font-size: 24px;
  margin: 0 0 8px;
}
.sub {
  color: #64748b;
  margin: 0 0 16px;
}
.guarantee {
  background: rgba(99, 102, 241, 0.08);
  border-left: 3px solid #6366f1;
  padding: 10px 14px;
  border-radius: 6px;
  font-size: 13px;
  margin-bottom: 20px;
  line-height: 1.7;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}
.card-icon {
  margin-right: 6px;
}
.highlight {
  border: 1px solid #f59e0b;
}
.desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.8;
  opacity: 0.9;
}
.contact {
  margin-bottom: 16px;
}
.contact p {
  margin: 4px 0;
}
.notice {
  font-size: 12px;
  opacity: 0.7;
  line-height: 1.7;
  border-top: 1px dashed #94a3b8;
  padding-top: 12px;
}
</style>
