<template>
  <div ref="portalRoot" class="portal">
    <site-header transparent :frosted="scrolled" />
    <main>
      <section ref="heroRef" class="hero" aria-labelledby="hero-title">
        <div class="hero-slides" aria-hidden="true">
          <video
            v-for="(slide, index) in heroSlides"
            :key="slide.src"
            :ref="(el) => setHeroVideoRef(el, index)"
            class="hero-video"
            :class="{ 'is-active': activeSlide === index }"
            :src="visitedSlides[index] ? slide.src : undefined"
            :poster="slide.poster"
            muted
            playsinline
            preload="none"
            @timeupdate="updateHeroProgress(index, $event)"
            @ended="onHeroEnded(index)"
          />
        </div>
        <div class="hero-shade" />
        <div class="hero-copy">
          <h1 id="hero-title">追问未来</h1>
          <p>助您实现远大抱负</p>
        </div>
        <div class="hero-bottom">
          <div class="hero-actions">
            <el-button @click="router.push('/courses')">浏览所有课程</el-button>
            <button type="button" class="hero-ghost" @click="router.push('/my-courses')">进入我的课程</button>
            <button type="button" class="hero-ghost" @click="router.push('/chat')">AI 助手</button>
          </div>
          <div class="hero-controls" role="group" aria-label="视频轮播">
            <button
              v-for="(slide, index) in heroSlides"
              :key="slide.src"
              type="button"
              class="hero-indicator"
              :class="{ 'is-active': activeSlide === index }"
              :aria-label="'切换至' + slide.name"
              :aria-pressed="activeSlide === index ? 'true' : 'false'"
              @click="selectHeroSlide(index)"
            >
              <span class="hero-progress-track" aria-hidden="true">
                <span
                  class="hero-progress-fill"
                  :style="{ transform: 'scaleX(' + (activeSlide === index ? heroProgress : 0) + ')' }"
                />
              </span>
            </button>
          </div>
          <button type="button" class="scroll-services" aria-label="查看课程方向" @click="scrollToDirections">
            <el-icon aria-hidden="true"><ArrowDown /></el-icon>
          </button>
        </div>
      </section>

      <section id="directions" ref="directionsRef" class="service-section section-wrap" aria-labelledby="directions-title">
        <div class="section-heading">
          <div>
            <h2 id="directions-title">探索系统化学习路径</h2>
            <p>按技术方向与细分专题循序渐进，建立扎实的工程与 AI 能力。</p>
          </div>
          <router-link to="/courses">
            查看全部课程 <el-icon aria-hidden="true"><TopRight /></el-icon>
          </router-link>
        </div>
        <div class="service-grid">
          <router-link
            v-for="item in subjects"
            :key="item.id"
            class="service-card"
            :to="{ path: '/courses', query: { subjectParentId: item.id } }"
          >
            <el-icon class="service-icon" aria-hidden="true">
              <component :is="iconMap[item.icon] || Cpu" />
            </el-icon>
            <h3>{{ item.title }}</h3>
            <p>{{ item.description }}</p>
            <small>{{ item.children.length }} 个细分专题</small>
            <span>进入方向 <el-icon aria-hidden="true"><TopRight /></el-icon></span>
          </router-link>
        </div>
      </section>

      <section class="study-story story" aria-labelledby="study-title">
        <div class="section-wrap study-layout">
          <div class="study-copy">
            <h2 id="study-title" class="story-title"><span>学什么方向，</span><span>从真实目标开始。</span></h2>
            <p>想把大模型用进业务，还是想搭建前端界面、后端服务或数据库？从你想解决的问题出发，选择技术方向，再按细分专题安排学习。</p>
            <router-link class="story-link" to="/courses">
              浏览全部课程目录 <el-icon aria-hidden="true"><TopRight /></el-icon>
            </router-link>
          </div>
          <figure class="study-photo">
            <img src="@/assets/portal/story-desk.jpg" alt="柔和自然光下的软件工程书桌、系统架构草图与工作笔记本" loading="lazy">
          </figure>
        </div>
      </section>

      <section class="field-story story" aria-labelledby="field-title">
        <img src="@/assets/portal/story-ai-lab.jpg" alt="深色哑光 AI 算力机柜与精密工程实验台" loading="lazy">
        <div class="section-wrap field-copy">
          <h2 id="field-title" class="story-title"><span>把课程里的知识，</span><span>落到工程实践。</span></h2>
          <p>跟着系统化课节打好基础，在真实项目中练习如何运用所学。打开我的课程，就能找到已购课程，接着完成下一节。</p>
          <router-link class="story-link" to="/my-courses">
            打开我的课程 <el-icon aria-hidden="true"><TopRight /></el-icon>
          </router-link>
        </div>
      </section>

      <section class="event-story story section-wrap" aria-labelledby="event-title">
        <figure class="event-photo">
          <img src="@/assets/portal/story-team-study.jpg" alt="明亮现代工作室中专注使用笔记本协作研习的开发者团队" loading="lazy">
        </figure>
        <div class="event-copy">
          <h2 id="event-title" class="story-title">专注你的学习节奏</h2>
          <p>在个人中心查看已购课程、回顾课节进度，也可以管理账号资料。随时了解自己学到了哪里，再安排下一次学习。</p>
          <el-button type="primary" class="event-action" @click="router.push('/ucenter')">前往个人中心</el-button>
        </div>
      </section>

      <section class="about-section" aria-labelledby="about-title">
        <div class="about-visual">
          <img src="@/assets/portal/about-mentorship.jpg" alt="资深工程师导师与学员在木桌旁交流系统架构方案" loading="lazy">
        </div>
        <div class="about-copy">
          <h2 id="about-title">连接工程，服务成长</h2>
          <p>从技术基础到项目实践，码帮主学院把课程、学习进度和个人档案汇集在一起，方便你持续学习。</p>
          <router-link to="/courses">
            进入课程广场 <el-icon aria-hidden="true"><TopRight /></el-icon>
          </router-link>
          <div class="consult-entry">
            <h3>准备好开始今天的学习了吗？</h3>
            <div class="entry-actions">
              <el-button type="primary" @click="router.push('/my-courses')">立即查看我的课程</el-button>
              <el-button plain @click="showMoreServices">了解更多服务</el-button>
            </div>
          </div>
        </div>
      </section>
    </main>

    <footer class="portal-footer">
      <div class="section-wrap">
        <strong>码帮主学院</strong>
        <p>让每一次技术学习更有方向</p>
        <nav aria-label="页脚导航">
          <router-link to="/courses">所有课程</router-link>
          <router-link to="/my-courses">我的课程</router-link>
          <router-link to="/ucenter">个人中心</router-link>
        </nav>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowDown, Coin, Connection, Cpu, Monitor, TopRight } from '@element-plus/icons-vue'
import SiteHeader from '@/components/SiteHeader.vue'
import { subjectTree } from '@/constants/subjects'
import aiComputeVideo from '@/assets/portal/hero-ai-compute.mp4'
import aiComputePoster from '@/assets/portal/hero-ai-compute.jpg'
import codingVideo from '@/assets/portal/hero-coding.mp4'
import codingPoster from '@/assets/portal/hero-coding.jpg'
import techTeamVideo from '@/assets/portal/hero-tech-team.mp4'
import techTeamPoster from '@/assets/portal/hero-tech-team.jpg'

const iconMap = { Cpu, Monitor, Connection, Coin }

const heroSlides = [
  { src: aiComputeVideo, poster: aiComputePoster, name: 'AI 算力架构' },
  { src: codingVideo, poster: codingPoster, name: '工程代码开发' },
  { src: techTeamVideo, poster: techTeamPoster, name: '技术团队研习' }
]

const router = useRouter()
const subjects = subjectTree

const portalRoot = ref(null)
const heroRef = ref(null)
const directionsRef = ref(null)
const heroVideos = []

const scrolled = ref(false)
const activeSlide = ref(0)
const visitedSlides = reactive({})
const heroProgress = ref(0)
const heroReducedMotion = ref(false)
const heroHidden = ref(false)
const heroInView = ref(true)

let heroMotionMedia = null
let revealObserver = null

function setHeroVideoRef(el, index) {
  if (el) heroVideos[index] = el
}

const heroCanRotate = computed(() => heroInView.value && !heroReducedMotion.value && !heroHidden.value)

watch(heroCanRotate, () => {
  syncHeroPlayback()
})

function observeReveals() {
  if (!window.IntersectionObserver || !portalRoot.value) return
  revealObserver = new IntersectionObserver(
    (entries, observer) => {
      entries.forEach(({ isIntersecting, target }) => {
        if (!isIntersecting) return
        target.classList.remove('awaiting-reveal')
        observer.unobserve(target)
      })
    },
    { rootMargin: '0px 0px -5% 0px' }
  )

  portalRoot.value
    .querySelectorAll('.section-heading, .service-grid, .story, .about-visual, .about-copy')
    .forEach((element) => {
      element.classList.add('awaiting-reveal')
      revealObserver.observe(element)
    })
}

function updateScroll() {
  scrolled.value = window.scrollY > 40
  if (heroRef.value) {
    heroInView.value = heroRef.value.getBoundingClientRect().bottom > 0
  }
}

function updateHeroMotion() {
  heroReducedMotion.value = Boolean(heroMotionMedia?.matches)
}

function updateHeroVisibility() {
  heroHidden.value = document.hidden
}

function syncHeroPlayback() {
  const index = activeSlide.value
  const video = heroVideos[index]
  if (!video) return
  if (!heroCanRotate.value) {
    video.pause()
    return
  }
  if (video.ended) {
    onHeroEnded(index)
    return
  }

  visitedSlides[index] = true
  nextTick(() => {
    const currentVideo = heroVideos[index]
    if (!currentVideo || activeSlide.value !== index || !heroCanRotate.value) return
    currentVideo.muted = true
    const playback = currentVideo.play()
    if (playback) playback.catch(() => {})
  })
}

function updateHeroProgress(index, event) {
  const { currentTime, duration } = event.target
  if (index === activeSlide.value && duration > 0) {
    heroProgress.value = Math.min(currentTime / duration, 1)
  }
}

function onHeroEnded(index) {
  if (index === activeSlide.value && heroCanRotate.value) {
    selectHeroSlide((index + 1) % heroSlides.length)
  }
}

function selectHeroSlide(index) {
  const prevVideo = heroVideos[activeSlide.value]
  if (prevVideo) prevVideo.pause()
  const nextVideo = heroVideos[index]
  if (nextVideo && nextVideo.readyState > 0) nextVideo.currentTime = 0
  heroProgress.value = 0
  activeSlide.value = index
  syncHeroPlayback()
}

function scrollToDirections() {
  directionsRef.value?.scrollIntoView({ behavior: heroReducedMotion.value ? 'auto' : 'smooth' })
}

function showMoreServices() {
  ElMessage.info('当前模块暂未接入额外接口，敬请期待')
}

onMounted(() => {
  heroMotionMedia = window.matchMedia('(prefers-reduced-motion: reduce)')
  updateHeroMotion()
  updateHeroVisibility()
  updateScroll()
  window.addEventListener('scroll', updateScroll, { passive: true })
  window.addEventListener('resize', updateScroll)
  document.addEventListener('visibilitychange', updateHeroVisibility)
  if (heroMotionMedia.addEventListener) {
    heroMotionMedia.addEventListener('change', updateHeroMotion)
  } else {
    heroMotionMedia.addListener(updateHeroMotion)
  }
  observeReveals()
  syncHeroPlayback()
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', updateScroll)
  window.removeEventListener('resize', updateScroll)
  document.removeEventListener('visibilitychange', updateHeroVisibility)
  if (heroMotionMedia) {
    if (heroMotionMedia.removeEventListener) {
      heroMotionMedia.removeEventListener('change', updateHeroMotion)
    } else {
      heroMotionMedia.removeListener(updateHeroMotion)
    }
  }
  if (revealObserver) revealObserver.disconnect()
  heroVideos.forEach((video) => video?.pause())
})
</script>

<style scoped>
.portal {
  --portal-nav-height: 60px;
  color: var(--claude-ink);
  background: var(--claude-bg);
}

.section-wrap {
  width: min(1280px, calc(100% - 112px));
  margin: auto;
}

.hero {
  position: relative;
  min-height: 440px;
  height: 100vh;
  height: 100dvh;
  color: var(--claude-card);
  overflow: hidden;
}

.hero-shade,
.hero-video {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.hero-slides {
  position: absolute;
  inset: 0;
  background: var(--claude-ink);
}

.hero-video {
  object-fit: cover;
  opacity: 0;
  transition: opacity .4s ease;
}

.hero-video:nth-child(2) {
  filter: brightness(.92);
}

.hero-video:nth-child(3) {
  filter: brightness(.88);
}

.hero-video.is-active {
  opacity: 1;
}

.hero-shade {
  background: linear-gradient(180deg, rgba(28, 22, 18, .50), rgba(28, 22, 18, .32) 40%, rgba(24, 19, 16, .20) 68%, rgba(24, 19, 16, .58));
}

.hero-copy {
  position: absolute;
  top: 44%;
  left: 24px;
  right: 24px;
  transform: translateY(-50%);
  text-align: center;
}

.hero h1 {
  font-family: var(--claude-serif);
  margin: 0 0 20px;
  font-size: clamp(48px, 5.8vw, 84px);
  font-weight: 700;
  letter-spacing: .04em;
  line-height: 1.2;
  text-shadow: 0 2px 24px rgba(20, 16, 12, .28);
}

.hero-copy p {
  margin: 0;
  font-family: var(--claude-serif);
  font-size: clamp(18px, 2vw, 28px);
  font-weight: 700;
  letter-spacing: .06em;
  line-height: 1.5;
  text-shadow: 0 1px 16px rgba(20, 16, 12, .26);
}

.hero-bottom {
  position: absolute;
  bottom: 28px;
  width: 100%;
  text-align: center;
}

.hero-actions {
  display: flex;
  align-items: stretch;
  justify-content: center;
  gap: 20px;
}

.hero-actions .el-button,
.hero-actions .hero-ghost {
  min-width: 224px;
  padding: 19px 32px;
  border-radius: 6px;
  font-size: 16px;
  letter-spacing: 1px;
  height: auto;
}

.hero-actions .el-button {
  background: var(--claude-card);
  color: var(--claude-ink);
  border: 1px solid var(--claude-card);
}

.hero-actions .el-button:hover,
.hero-actions .el-button:focus {
  background: var(--claude-surface);
}

.hero-actions .hero-ghost {
  background: transparent;
  color: var(--claude-card);
  border: 1px solid #ffffffc4;
  cursor: pointer;
  transition: background .2s;
}

.hero-actions .hero-ghost:hover {
  background: #ffffff20;
}

.hero-controls {
  gap: 6px;
  width: max-content;
  margin: 14px auto 0;
}

.hero-controls,
.hero-indicator {
  display: flex;
  justify-content: center;
  align-items: center;
}

.hero-indicator {
  width: 44px;
  height: 32px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--claude-card);
  cursor: pointer;
}

.hero-progress-track {
  display: block;
  width: 44px;
  height: 3px;
  overflow: hidden;
  background: hsla(0, 0%, 100%, .44);
}

.hero-progress-fill {
  display: block;
  height: 100%;
  background: var(--claude-card);
  transform-origin: left;
}

.hero-indicator.is-active .hero-progress-fill {
  transition: transform .22s linear;
}

.hero-indicator.is-active .hero-progress-track,
.hero-indicator:hover .hero-progress-track {
  background: hsla(0, 0%, 100%, .63);
}

.scroll-services {
  display: block;
  margin: 8px auto 0;
  width: 44px;
  height: 35px;
  border: 0;
  color: var(--claude-card);
  background: none;
  font-size: 26px;
  cursor: pointer;
}

.service-section {
  padding-top: 70px;
  padding-bottom: 82px;
  scroll-margin-top: calc(var(--portal-nav-height) + 1px);
}

.section-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
  margin-bottom: 46px;
}

.about-copy h2,
.section-heading h2 {
  font-family: var(--claude-serif);
  font-size: 32px;
  font-weight: 500;
  letter-spacing: 1px;
  margin: 0 0 16px;
}

.about-copy p,
.section-heading p {
  color: var(--claude-muted);
  font-size: 14px;
  line-height: 1.9;
}

.about-copy > a,
.section-heading > a {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--claude-accent);
  font-size: 13px;
  white-space: nowrap;
}

.service-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
}

.service-card {
  min-width: 0;
  padding: 10px 26px;
  border-left: 1px solid var(--claude-border);
  transition: background .2s;
}

.service-card:first-child {
  padding-left: 0;
  border-left: 0;
}

.service-card:hover {
  background: var(--claude-surface);
}

.service-icon {
  font-size: 27px;
  color: var(--claude-ink);
}

.service-card h3 {
  font-size: 20px;
  font-weight: 500;
  margin: 22px 0 14px;
}

.service-card p {
  color: var(--claude-muted);
  line-height: 1.9;
  font-size: 13px;
  min-height: 52px;
}

.service-card small {
  color: var(--claude-muted);
  font-size: 12px;
}

.service-card span {
  display: flex;
  width: fit-content;
  align-items: center;
  gap: 4px;
  margin-top: 25px;
  font-size: 12px;
  color: var(--claude-accent);
}

.about-section {
  display: grid;
  grid-template-columns: 1fr 1fr;
  background: var(--claude-surface);
  border-top: 1px solid var(--claude-border);
}

.about-visual {
  min-height: 560px;
  overflow: hidden;
}

.about-visual img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center;
}

.about-copy {
  align-self: center;
  padding: 58px 12%;
}

.about-copy > p {
  max-width: 420px;
  margin-bottom: 26px;
}

.consult-entry {
  border-top: 1px solid var(--claude-border);
  margin-top: 44px;
  padding-top: 28px;
}

.consult-entry h3 {
  font-size: 20px;
  font-weight: 500;
  line-height: 1.7;
}

.entry-actions,
.portal-footer nav {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 18px;
}

.entry-actions .el-button + .el-button {
  margin-left: 0;
}

.portal-footer {
  padding: 42px 0;
  background: var(--claude-bg);
  border-top: 1px solid var(--claude-border);
}

.portal-footer .section-wrap {
  display: flex;
  align-items: center;
  gap: 32px;
  flex-wrap: wrap;
}

.portal-footer strong {
  font-family: var(--claude-serif);
  font-size: 20px;
  font-weight: 600;
  letter-spacing: 2px;
}

.portal-footer a,
.portal-footer p {
  font-size: 12px;
  color: var(--claude-muted);
}

.portal-footer nav {
  margin-left: auto;
}

.portal-footer a:hover {
  color: var(--claude-ink);
}

.about-copy > a:hover,
.about-copy > a:focus,
.section-heading > a:hover,
.section-heading > a:focus,
.service-card:hover span,
.service-card:focus span,
.study-copy .story-link:hover,
.study-copy .story-link:focus {
  color: var(--claude-accent-hover);
}

.story figure {
  margin: 0;
}

.story img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.story-title {
  font-family: var(--claude-serif);
  margin: 0;
  font-size: clamp(34px, 3.6vw, 60px);
  line-height: 1.27;
  font-weight: 500;
  letter-spacing: -.025em;
}

.story-title span {
  display: block;
}

.story p {
  max-width: 31em;
  margin: 24px 0 30px;
  font-size: 16px;
  line-height: 1.95;
}

.story-link {
  display: inline-flex;
  gap: 12px;
  align-items: center;
  padding-bottom: 6px;
  border-bottom: 1px solid currentColor;
  font-size: 14px;
}

.study-copy .story-link {
  color: var(--claude-accent);
}

.study-story {
  background: var(--claude-surface);
  padding: clamp(72px, 8vw, 140px) 0;
}

.event-story,
.study-layout {
  display: grid;
  align-items: center;
  gap: clamp(38px, 6vw, 100px);
}

.study-layout {
  grid-template-columns: 4fr 6fr;
}

.study-photo {
  overflow: hidden;
  aspect-ratio: 1.32;
}

.event-copy p,
.study-copy p {
  color: var(--claude-muted);
}

.field-story {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  display: flex;
  align-items: flex-end;
  min-height: clamp(520px, 84vh, 980px);
  background: var(--claude-ink);
  color: var(--claude-card);
}

.field-story > img,
.field-story:after {
  position: absolute;
  inset: 0;
  z-index: -2;
}

.field-story > img {
  object-position: center 55%;
}

.field-story:after {
  content: "";
  z-index: -1;
  background: linear-gradient(90deg, rgba(26, 22, 19, .90), rgba(26, 22, 19, .58) 48%, transparent 90%);
}

.field-copy {
  margin: 0 auto;
  padding-block: clamp(62px, 9vh, 120px);
}

.event-story {
  grid-template-columns: 1.15fr 1fr;
  padding-block: clamp(80px, 9vw, 150px);
}

.event-photo {
  overflow: hidden;
  aspect-ratio: 1.64;
}

.event-action {
  padding: 14px 24px;
  height: auto;
}

@media (max-width: 800px) {
  .event-story,
  .study-layout {
    grid-template-columns: 1fr;
  }

  .field-story {
    min-height: 520px;
  }
}

@media (min-width: 801px) and (prefers-reduced-motion: no-preference) {
  .study-photo {
    transition: clip-path 1.1s ease-in-out;
    clip-path: inset(0);
  }

  .study-story.awaiting-reveal:not(:focus-within) .study-photo {
    clip-path: inset(0 70% 0 0);
  }

  .study-copy .story-title span {
    transition: opacity .72s ease-out, transform .85s ease-out;
  }

  .study-copy .story-title span + span {
    transition-delay: .17s;
  }

  .study-story.awaiting-reveal:not(:focus-within) .story-title span {
    transform: translateY(.45em);
    opacity: 0;
  }

  .field-story > img {
    transition: transform 1.5s ease-in-out;
  }

  .field-story.awaiting-reveal > img {
    transform: scale(1.075);
  }

  .field-copy {
    transition: opacity .85s ease-out .17s;
  }

  .field-story.awaiting-reveal:not(:focus-within) .field-copy {
    opacity: 0;
  }

  .event-photo {
    transition: transform .95s ease-out, opacity .78s ease-out;
  }

  .event-copy {
    transition: transform .88s ease-out .12s, opacity .75s ease-out .12s;
  }

  .event-story.awaiting-reveal:not(:focus-within) .event-photo {
    transform: translateX(-26px);
    opacity: 0;
  }

  .event-story.awaiting-reveal:not(:focus-within) .event-copy {
    transform: translateX(18px);
    opacity: 0;
  }
}

@media (min-width: 801px) and (prefers-reduced-motion: no-preference) {
  .about-copy,
  .about-visual,
  .section-heading,
  .service-grid {
    transition: opacity .68s ease-out, transform .72s ease-out;
  }

  .about-copy,
  .service-grid {
    transition-delay: .14s;
  }

  .awaiting-reveal:not(.story):not(:focus-within) {
    opacity: 0;
    transform: translateY(10px);
  }
}

@media (max-width: 800px) {
  .portal {
    --portal-nav-height: 94px;
  }

  .section-wrap {
    width: calc(100% - 48px);
  }

  .hero {
    min-height: 580px;
  }

  .hero-copy {
    top: 43%;
  }

  .service-grid {
    grid-template-columns: 1fr 1fr;
    gap: 30px 0;
  }

  .service-card:nth-child(3) {
    border-left: 0;
    padding-left: 0;
  }

  .about-section {
    grid-template-columns: 1fr;
  }

  .about-visual {
    min-height: 320px;
    max-height: 400px;
  }

  .about-copy {
    padding: 40px 24px;
  }

  .portal-footer .section-wrap {
    gap: 16px 24px;
  }

  .portal-footer nav {
    margin-left: 0;
  }
}

@media (max-width: 480px) {
  .hero h1 {
    font-size: 40px;
    letter-spacing: .04em;
  }

  .hero-copy p {
    font-size: 16px;
    letter-spacing: .05em;
  }

  .hero-actions {
    gap: 12px;
    padding: 0 24px;
  }

  .hero-actions .el-button,
  .hero-actions .hero-ghost {
    min-width: 0;
    flex: 1;
    padding: 16px 10px;
    font-size: 13px;
  }

  .service-section {
    padding-top: 42px;
    padding-bottom: 44px;
  }

  .section-heading {
    display: block;
  }

  .about-copy h2,
  .section-heading h2 {
    font-size: 27px;
  }

  .section-heading > a {
    display: inline-block;
    margin-top: 12px;
  }

  .service-card {
    padding: 8px 14px;
  }

  .service-card h3 {
    font-size: 18px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero-video,
  .hero-indicator.is-active .hero-progress-fill {
    transition: none;
  }
}
</style>
