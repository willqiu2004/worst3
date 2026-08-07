<template>
  <el-tooltip content="用药知识助手" placement="left">
    <!-- 聊天页自身不显示悬浮入口，避免出现点击后仍跳到当前页的按钮。 -->
    <button
      v-if="$route.path !== '/rag/chat'"
      class="rag-floating-button"
      type="button"
      aria-label="打开用药知识助手"
      @click="$router.push('/rag/chat')">
      <i class="el-icon-chat-dot-round"></i>
    </button>
  </el-tooltip>
</template>

<script>
// 该组件只负责提供全局入口；登录权限和角色权限由 Vue Router 与后端统一处理。
export default {
  name: 'RagFloatingButton'
}
</script>

<style scoped>
.rag-floating-button {
  position: fixed;
  z-index: 1200;
  right: 28px;
  bottom: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 58px;
  height: 58px;
  border: 0;
  border-radius: 50%;
  color: #fff;
  background: linear-gradient(145deg, #2d8d6a, #176047);
  box-shadow: 0 10px 28px rgba(24, 88, 68, .3);
  cursor: pointer;
  font-size: 25px;
  animation: rag-breathe 2.8s ease-in-out infinite;
  transition: transform .18s ease, box-shadow .18s ease;
}

.rag-floating-button:hover,
.rag-floating-button:focus {
  outline: none;
  box-shadow: 0 13px 32px rgba(24, 88, 68, .38);
  transform: translateY(-2px) scale(1.04);
}

@keyframes rag-breathe {
  0%, 100% { box-shadow: 0 10px 28px rgba(24, 88, 68, .28); }
  50% { box-shadow: 0 10px 34px rgba(45, 141, 106, .48); }
}

@media (max-width: 820px) {
  .rag-floating-button {
    right: 18px;
    bottom: 78px;
    width: 52px;
    height: 52px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .rag-floating-button { animation: none; }
}
</style>
