<template>
  <router-view />
</template>

<script setup>
</script>

<style>
#admin-app, #admin-app *, #admin-app *::before, #admin-app *::after { box-sizing: border-box; }
#admin-app {
  font-family: 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
  -webkit-text-size-adjust: 100%;
  --el-border-radius-base: 8px;
}
.admin-page .toolbar, .admin-page .page-heading { flex-wrap: wrap; gap: 10px; }
.admin-page .toolbar > * { max-width: 100%; }
.admin-page .pagination-wrap { overflow-x: auto; }
.admin-page .el-card { border-radius: 12px; box-shadow: 0 4px 18px #1a365808; }
.admin-page .el-table { --el-table-header-bg-color: #f5f7fb; --el-table-row-hover-bg-color: #eff5ff; }
.admin-page .el-table .cell { line-height: 1.65; }
.el-dialog, .el-drawer { max-width: calc(100% - 24px); overflow-wrap: anywhere; }
@media (max-width: 760px), (pointer: coarse) {
  #admin-app input, #admin-app textarea, .el-dialog input, .el-dialog textarea { font-size: 16px; }
  .admin-page .el-card { --el-card-padding: 12px; }
}
</style>
