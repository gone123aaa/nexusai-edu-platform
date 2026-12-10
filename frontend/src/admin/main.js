import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'normalize.css/normalize.css'
import 'element-plus/dist/index.css'

import AdminApp from './App.vue'
import adminRouter from './router'

const app = createApp(AdminApp)

app.use(createPinia())
app.use(adminRouter)
app.use(ElementPlus, { locale: zhCn })

app.mount('#admin-app')
