<template>
  <section class="rag-page">
    <!-- 左侧列表中的每个对话只属于当前登录用户，后端还会再次校验 user_id。 -->
    <aside class="conversation-panel">
      <el-button class="new-button" type="primary" icon="el-icon-plus" @click="newConversation">新建对话</el-button>
      <div class="conversation-list">
        <button
          v-for="item in conversations"
          :key="item.id"
          class="conversation-item"
          :class="{ active: currentId === item.id }"
          type="button"
          @click="selectConversation(item.id)">
          <span>{{ item.title || '新对话' }}</span>
          <small>{{ item.messageCount || 0 }} 条消息</small>
        </button>
      </div>
    </aside>

    <div class="chat-card">
      <header class="chat-header">
        <el-button type="text" icon="el-icon-arrow-left" @click="goBack">返回</el-button>
        <div>
          <h1>用药知识助手</h1>
          <p>回答仅依据管理员确认并启用的知识资料</p>
        </div>
        <el-button type="text" icon="el-icon-delete" :disabled="!currentId || loading" @click="clearConversation">清空当前对话</el-button>
      </header>

      <main ref="messageList" v-loading="initializing" class="message-list">
        <div v-if="!initializing && !messages.length" class="welcome">
          <div class="assistant-mark"><i class="el-icon-first-aid-kit"></i></div>
          <h2>你好，我是用药知识助手</h2>
          <p>你可以询问已收录药品的用法、禁忌、不良反应、相互作用和储存要求。</p>
          <div class="suggestions">
            <button v-for="question in suggestions" :key="question" type="button" @click="sendSuggestion(question)">
              {{ question }}
            </button>
          </div>
        </div>

        <!-- 用户问题和助手回答共用消息结构；只有助手回答可以展示知识来源。 -->
        <article
          v-for="message in messages"
          :key="message.localId || message.id"
          class="message-row"
          :class="message.role === 'USER' ? 'user-row' : 'assistant-row'">
          <div class="message-bubble" :class="{ failed: message.failed }">
            <div class="message-role">{{ message.role === 'USER' ? '你' : '用药知识助手' }}</div>
            <div class="message-content">{{ message.content }}</div>
            <div v-if="message.pending" class="pending-text"><i class="el-icon-loading"></i> 正在查询用药资料</div>
            <div v-if="message.failed" class="failed-text">
              {{ message.error || '发送失败' }}
              <el-button type="text" :disabled="loading" @click="retry(message)">重试</el-button>
            </div>
            <!-- references 来自后端本次实际检索到的知识块，不是模型自行编写的来源。 -->
            <div v-if="message.role === 'ASSISTANT'" class="reference-area">
              <el-collapse v-if="message.references && message.references.length" v-model="openSources">
                <el-collapse-item :name="String(message.id || message.localId)">
                  <template slot="title">
                    <i class="el-icon-document"></i>&nbsp;资料来源（{{ message.references.length }}）
                  </template>
                  <div v-for="(reference, index) in message.references" :key="reference.id || index" class="reference-item">
                    <strong>{{ reference.documentName }}</strong>
                    <span>{{ reference.source || '来源未标注' }}</span>
                    <small>
                      {{ reference.medicineName || '药品未标注' }}
                      <template v-if="reference.pageNumber"> · 第 {{ reference.pageNumber }} 页</template>
                    </small>
                  </div>
                </el-collapse-item>
              </el-collapse>
              <p v-else class="no-reference">当前回答未检索到有效知识库来源</p>
            </div>
          </div>
        </article>

        <article v-if="loading" class="message-row assistant-row">
          <div class="message-bubble typing"><i class="el-icon-loading"></i> 正在查询用药资料…</div>
        </article>
      </main>

      <!-- 输入区在请求期间禁用，配合后端 ChatRequestGuard 防止重复问题。 -->
      <footer class="composer-area">
        <el-alert
          v-if="errorMessage"
          class="chat-error"
          :title="errorMessage"
          type="error"
          show-icon
          closable
          @close="errorMessage = ''" />
        <div class="composer">
          <el-input
            v-model="question"
            type="textarea"
            :rows="3"
            :maxlength="1000"
            show-word-limit
            resize="none"
            placeholder="请输入用药知识问题。Enter 发送，Shift+Enter 换行"
            @keydown.native="handleKeydown" />
          <el-button
            type="primary"
            icon="el-icon-s-promotion"
            :disabled="!question.trim() || loading"
            :loading="loading"
            @click="send">发送</el-button>
        </div>
        <p class="disclaimer">
          本助手仅根据平台知识库提供用药知识参考，不能替代医生或药师的诊断与指导。请勿自行调整药物剂量、停药或更换药物。如出现严重不适，请及时联系医生或急救机构。
        </p>
      </footer>
    </div>
  </section>
</template>

<script>
import { del, get, post } from '@/services/api'

export default {
  name: 'RagChat',
  // 功能：创建对话列表、当前消息、输入框、加载状态和推荐问题等页面状态。
  data: function () {
    return {
      conversations: [],
      currentId: null,
      messages: [],
      question: '',
      initializing: true,
      loading: false,
      errorMessage: '',
      openSources: [],
      localSequence: 0,
      suggestions: [
        '这个药主要用于什么情况？',
        '忘记服药应该怎么办？',
        '药品应该如何保存？',
        '常见的不良反应有哪些？',
        '两种药一起服用需要注意什么？'
      ]
    }
  },
  // 功能：组件创建后恢复最近对话；没有历史时自动建立空对话。
  created: function () {
    // 先恢复最近对话；新用户没有历史时自动创建一个空对话。
    this.initialize()
  },
  methods: {
    // 功能：初始化对话列表，并选择最近对话或创建第一个新对话。
    initialize: function () {
      this.initializing = true
      get('/rag/conversations').then(function (items) {
        // 功能：标准化对话列表，并决定加载最近对话还是创建空对话。
        this.conversations = Array.isArray(items) ? items : []
        if (this.conversations.length) {
          // 后端按 updatedAt 倒序返回，因此第一项是最近使用的对话。
          return this.selectConversation(this.conversations[0].id)
        }
        return this.newConversation()
      }.bind(this)).catch(function (error) {
        // 功能：记录初始化错误，交给聊天页顶部错误提示展示。
        this.errorMessage = error.message
      }.bind(this)).finally(function () {
        // 功能：结束初始化遮罩并把消息区域滚动到底部。
        this.initializing = false
        this.scrollToBottom()
      }.bind(this))
    },
    // 功能：重新读取对话标题、更新时间和消息数量。
    refreshConversations: function () {
      // 问答成功后刷新标题、更新时间和 messageCount，不重新加载消息正文。
      return get('/rag/conversations').then(function (items) {
        // 功能：用服务端最新排序结果替换本地对话列表。
        this.conversations = Array.isArray(items) ? items : []
      }.bind(this))
    },
    // 功能：创建新会话并清空当前页面中的消息和输入内容。
    newConversation: function () {
      // 请求进行中禁止切换到新会话，避免回答落库后显示在错误的本地会话中。
      if (this.loading) return Promise.resolve()
      return post('/rag/conversations', {}).then(function (conversation) {
        // 功能：切换到后端新建的会话并刷新左侧列表。
        this.currentId = conversation.id
        this.messages = []
        this.question = ''
        return this.refreshConversations()
      }.bind(this)).catch(function (error) {
        // 功能：保存新建会话失败信息供页面展示。
        this.errorMessage = error.message
      }.bind(this))
    },
    // 功能：校验交互状态后加载指定会话的消息和知识引用。
    selectConversation: function (id) {
      if (this.loading || !id) return Promise.resolve()
      this.currentId = id
      this.initializing = true
      return get('/rag/conversations/' + id + '/messages').then(function (data) {
        // 用户快速切换时，丢弃已经过时的旧请求响应。
        if (this.currentId !== id) return
        // 功能：把服务端持久化消息及 references 写入当前聊天区。
        this.messages = data.messages || []
        this.errorMessage = ''
        this.scrollToBottom()
      }.bind(this)).catch(function (error) {
        // 功能：记录会话读取失败原因。
        this.errorMessage = error.message
      }.bind(this)).finally(function () {
        // 功能：无论结果如何都结束消息列表加载状态。
        this.initializing = false
      }.bind(this))
    },
    // 功能：确认后删除当前会话全部消息，并创建一个新的空会话。
    clearConversation: function () {
      if (!this.currentId) return
      this.$confirm('将删除当前对话及其中所有消息，是否继续？', '清空当前对话', { type: 'warning' }).then(function () {
        // 删除对话后端会通过外键级联删除消息和引用；随后创建新的空对话。
        // 功能：用户确认后调用当前会话删除接口。
        return del('/rag/conversations/' + this.currentId)
      }.bind(this)).then(function () {
        // 功能：旧会话删除成功后创建替代的新会话。
        return this.newConversation()
      }.bind(this)).then(function () {
        // 功能：完整的“删除并新建”流程成功后显示提示。
        this.$message.success('当前对话已清空')
      }.bind(this)).catch(function (error) {
        // 功能：忽略用户取消确认框，仅展示真实接口错误。
        if (error !== 'cancel' && error !== 'close') this.errorMessage = error.message || '清空失败'
      }.bind(this))
    },
    // 功能：把推荐问题填入输入框并复用正常发送流程。
    sendSuggestion: function (question) {
      this.question = question
      this.send()
    },
    // 功能：实现 Enter 发送、Shift+Enter 换行的输入行为。
    handleKeydown: function (event) {
      // Enter 发送，Shift+Enter 保留 textarea 的换行行为。
      if (event.key !== 'Enter' || event.shiftKey) return
      event.preventDefault()
      this.send()
    },
    // 功能：乐观显示用户消息，调用 RAG 接口，再追加回答和真实知识引用。
    send: function () {
      var content = this.question.trim()
      if (!content || this.loading) return
      if (!this.currentId) {
        // 极端情况下会话尚未创建，先建会话，再用原问题重新进入 send。
        this.newConversation().then(function () {
          // 功能：新会话建立成功后恢复原问题并再次发送。
          if (this.currentId) {
            this.question = content
            this.send()
          }
        }.bind(this))
        return
      }
      this.localSequence += 1
      // 先做乐观显示，让用户立即看到自己的问题；数据库消息 ID 要等后端返回。
      var localMessage = {
        localId: 'user-' + Date.now() + '-' + this.localSequence,
        role: 'USER',
        content: content,
        pending: true,
        failed: false,
        references: []
      }
      this.messages.push(localMessage)
      this.question = ''
      this.loading = true
      this.errorMessage = ''
      this.scrollToBottom()
      // 后端在一个请求内完成风险检测、检索、DeepSeek 生成和消息/引用落库。
      post('/rag/chat', { conversationId: this.currentId, question: content }).then(function (result) {
        // 功能：把本地问题改为已完成，并追加后端返回的助手回答。
        localMessage.pending = false
        this.messages.push({
          localId: 'assistant-' + result.messageId,
          id: result.messageId,
          role: 'ASSISTANT',
          content: result.answer,
          riskLevel: result.riskLevel,
          // 引用用于折叠面板展示文件、药品、来源和页码。
          references: result.references || []
        })
        return this.refreshConversations()
      }.bind(this)).catch(function (error) {
        // 失败的问题保留在界面并标记 failed，用户可点击重试而无需重新输入。
        // 功能：记录失败状态和错误信息，同时保留原问题用于一键重试。
        localMessage.pending = false
        localMessage.failed = true
        localMessage.error = error.message
        this.errorMessage = error.message
      }.bind(this)).finally(function () {
        // 功能：恢复发送按钮，并在 DOM 更新后滚动到最新消息。
        this.loading = false
        this.scrollToBottom()
      }.bind(this))
    },
    // 功能：移除失败的本地消息，把原内容放回输入框并重新发送。
    retry: function (message) {
      var content = message.content
      this.messages = this.messages.filter(function (item) {
        // 功能：保留除当前失败消息之外的所有本地消息。
        return item !== message
      })
      this.question = content
      this.send()
    },
    // 功能：等待 DOM 渲染结束后将聊天区域滚动到最后一条消息。
    scrollToBottom: function () {
      // 等 Vue 完成 DOM 更新后再滚动，否则新消息高度尚未计入 scrollHeight。
      this.$nextTick(function () {
        // 功能：读取消息容器的完整高度并更新滚动位置。
        var container = this.$refs.messageList
        if (container) container.scrollTop = container.scrollHeight
      })
    },
    // 功能：优先返回浏览器上一页，没有历史记录时回到系统首页。
    goBack: function () {
      if (window.history.length > 1) this.$router.go(-1)
      else this.$router.push('/home')
    }
  }
}
</script>

<style scoped>
.rag-page {
  display: grid;
  grid-template-columns: 230px minmax(0, 1fr);
  gap: 18px;
  height: calc(100vh - 116px);
  min-height: 610px;
}
.conversation-panel, .chat-card { border: 1px solid #dce8e2; border-radius: 14px; background: #fff; box-shadow: 0 8px 24px rgba(39, 82, 66, .06); }
.conversation-panel { overflow: auto; padding: 14px; }
.new-button { width: 100%; }
.conversation-list { display: grid; gap: 7px; margin-top: 14px; }
.conversation-item { width: 100%; padding: 11px 12px; border: 0; border-radius: 9px; color: #43564f; background: transparent; cursor: pointer; text-align: left; }
.conversation-item:hover, .conversation-item.active { color: #176047; background: #eaf5f0; }
.conversation-item span, .conversation-item small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conversation-item small { margin-top: 4px; color: #8b9993; }
.chat-card { display: grid; grid-template-rows: auto minmax(0, 1fr) auto; overflow: hidden; }
.chat-header { display: grid; grid-template-columns: 80px 1fr auto; align-items: center; gap: 12px; padding: 16px 20px; border-bottom: 1px solid #e6eee9; }
.chat-header h1 { margin: 0; color: #20312b; font-size: 21px; text-align: center; }
.chat-header p { margin: 4px 0 0; color: #87948e; font-size: 12px; text-align: center; }
.message-list { overflow-y: auto; padding: 22px clamp(16px, 4vw, 54px); background: #f8fbf9; }
.welcome { max-width: 720px; margin: 42px auto; color: #607169; text-align: center; }
.assistant-mark { display: inline-flex; align-items: center; justify-content: center; width: 62px; height: 62px; border-radius: 18px; color: #fff; background: #257b5d; font-size: 29px; }
.welcome h2 { margin: 18px 0 8px; color: #23372f; }
.suggestions { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; margin-top: 24px; }
.suggestions button { padding: 10px 14px; border: 1px solid #cbded5; border-radius: 18px; color: #32644f; background: #fff; cursor: pointer; }
.suggestions button:hover { border-color: #64a68c; background: #eff8f4; }
.message-row { display: flex; margin: 0 0 18px; }
.user-row { justify-content: flex-end; }
.message-bubble { max-width: min(78%, 760px); padding: 13px 16px; border-radius: 5px 16px 16px 16px; color: #34473f; background: #fff; box-shadow: 0 3px 12px rgba(36, 72, 58, .07); }
.user-row .message-bubble { border-radius: 16px 5px 16px 16px; color: #fff; background: #2c8162; }
.message-bubble.failed { border: 1px solid #f1b8b8; }
.message-role { margin-bottom: 7px; font-size: 12px; font-weight: 700; opacity: .72; }
.message-content { white-space: pre-wrap; word-break: break-word; line-height: 1.72; }
.pending-text, .failed-text { margin-top: 8px; font-size: 12px; opacity: .85; }
.failed-text { color: #ffd9d9; }
.typing { color: #547067; }
.reference-area { margin-top: 13px; padding-top: 9px; border-top: 1px solid #e5eee9; }
.reference-item { display: grid; gap: 3px; margin: 0 0 10px; padding: 9px 11px; border-radius: 7px; background: #f4f8f6; }
.reference-item span, .reference-item small { color: #73847c; }
.no-reference { margin: 0; color: #9a7464; font-size: 12px; }
.composer-area { padding: 14px 20px 12px; border-top: 1px solid #e2ebe6; background: #fff; }
.chat-error { margin-bottom: 10px; }
.composer { display: grid; grid-template-columns: minmax(0, 1fr) 100px; align-items: stretch; gap: 12px; }
.disclaimer { margin: 9px 0 0; color: #84928c; font-size: 11px; line-height: 1.55; text-align: center; }
@media (max-width: 820px) {
  .rag-page { display: block; height: auto; min-height: 0; }
  .conversation-panel { display: none; }
  .chat-card { height: calc(100vh - 100px); min-height: 580px; }
  .chat-header { grid-template-columns: 60px 1fr 70px; padding: 12px; }
  .chat-header p { display: none; }
  .message-list { padding: 16px 12px; }
  .message-bubble { max-width: 90%; }
  .composer-area { padding: 12px; }
  .composer { grid-template-columns: 1fr; }
}
</style>
