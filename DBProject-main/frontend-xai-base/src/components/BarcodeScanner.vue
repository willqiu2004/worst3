<template>
  <div class="scanner">
    <div class="scanner-input">
      <el-input
        ref="barcodeInput"
        v-model.trim="code"
        maxlength="255"
        clearable
        placeholder="点击后使用扫码枪扫描，或手工输入条码"
        @keyup.enter.native="submit">
        <i slot="prefix" class="el-input__icon el-icon-tickets"></i>
      </el-input>
      <el-button type="primary" plain @click="submit">查询条码</el-button>
      <el-button :disabled="!cameraAvailable" @click="openCamera">
        <i class="el-icon-camera"></i> 摄像头扫码
      </el-button>
    </div>
    <p class="form-tip">
      扫码枪会像键盘一样输入并回车；摄像头扫码依赖浏览器 BarcodeDetector 支持。不可用时仍可手工录入药品。
    </p>

    <el-dialog title="摄像头扫描条码" :visible.sync="cameraVisible" width="520px" :close-on-click-modal="false" @closed="stopCamera">
      <div class="camera-box">
        <video ref="video" autoplay muted playsinline></video>
        <div class="scan-frame"></div>
      </div>
      <p class="camera-tip">{{ cameraMessage }}</p>
      <span slot="footer">
        <el-button @click="cameraVisible = false">关闭</el-button>
      </span>
    </el-dialog>
  </div>
</template>

<script>
export default {
  name: 'BarcodeScanner',
  props: {
    value: { type: String, default: '' }
  },
  data: function () {
    return {
      code: this.value,
      cameraVisible: false,
      cameraAvailable: Boolean(window.BarcodeDetector && navigator.mediaDevices && navigator.mediaDevices.getUserMedia),
      cameraMessage: '请将药盒条码置于取景框内',
      stream: null,
      detector: null,
      scanHandle: null
    }
  },
  watch: {
    value: function (value) { this.code = value || '' },
    code: function (value) { this.$emit('input', value) }
  },
  beforeDestroy: function () {
    this.stopCamera()
  },
  methods: {
    submit: function () {
      if (!this.code) {
        this.$message.warning('请先扫描或输入条码')
        this.$refs.barcodeInput.focus()
        return
      }
      this.$emit('detected', this.code)
    },
    openCamera: function () {
      if (!this.cameraAvailable) {
        this.$message.info('当前浏览器不支持摄像头条码识别，请使用扫码枪或手工输入')
        return
      }
      this.cameraVisible = true
      this.$nextTick(this.startCamera)
    },
    startCamera: function () {
      this.cameraMessage = '正在打开摄像头…'
      navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
        .then(function (stream) {
          this.stream = stream
          this.$refs.video.srcObject = stream
          this.detector = new window.BarcodeDetector({
            formats: ['qr_code', 'data_matrix', 'ean_13', 'ean_8', 'code_128', 'code_39', 'upc_a', 'upc_e']
          })
          this.cameraMessage = '请将药盒条码置于取景框内'
          this.detectFrame()
        }.bind(this))
        .catch(function () {
          this.cameraMessage = '无法使用摄像头，请检查浏览器权限，或改用扫码枪/手工输入'
        }.bind(this))
    },
    detectFrame: function () {
      if (!this.cameraVisible || !this.detector || !this.$refs.video) return
      this.detector.detect(this.$refs.video).then(function (codes) {
        if (codes && codes.length) {
          this.code = codes[0].rawValue
          this.$emit('detected', this.code)
          this.cameraVisible = false
          this.$message.success('已识别条码')
          return
        }
        this.scanHandle = window.requestAnimationFrame(this.detectFrame)
      }.bind(this)).catch(function () {
        this.scanHandle = window.requestAnimationFrame(this.detectFrame)
      }.bind(this))
    },
    stopCamera: function () {
      if (this.scanHandle) window.cancelAnimationFrame(this.scanHandle)
      this.scanHandle = null
      if (this.stream) {
        this.stream.getTracks().forEach(function (track) { track.stop() })
      }
      this.stream = null
      this.detector = null
    }
  }
}
</script>

<style scoped>
.scanner {
  padding: 14px;
  border: 1px dashed #b9d4c8;
  border-radius: 10px;
  background: #f7fbf9;
}

.scanner-input {
  display: flex;
  gap: 8px;
}

.scanner-input .el-input {
  flex: 1;
}

.camera-box {
  position: relative;
  overflow: hidden;
  min-height: 280px;
  border-radius: 10px;
  background: #15221d;
}

.camera-box video {
  display: block;
  width: 100%;
  min-height: 280px;
  object-fit: cover;
}

.scan-frame {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 76%;
  height: 100px;
  border: 2px solid #7de1b7;
  border-radius: 8px;
  box-shadow: 0 0 0 999px rgba(0,0,0,.22);
  transform: translate(-50%, -50%);
}

.camera-tip {
  margin: 12px 0 0;
  color: #697a73;
  text-align: center;
}

@media (max-width: 640px) {
  .scanner-input {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
