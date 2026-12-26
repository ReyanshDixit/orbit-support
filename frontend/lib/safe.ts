const sourcePattern = /^\/(lessons|projects)\/[a-z0-9][a-z0-9_-]*(?:#[A-Za-z0-9_-]+)?$/;

export function safeSourceHref(source: string) {
  return sourcePattern.test(source) ? source : "/";
}
