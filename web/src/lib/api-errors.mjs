export function responseMessage(status, retryAfter) {
  switch (status) {
    case 404: return "未找到所选资料，请核对名称或重新选择。";
    case 400:
    case 422: return "提交的内容有误，请检查输入后重试。";
    case 429: return /^\d+$/.test(retryAfter ?? "")
      ? `请求过于频繁，请在 ${retryAfter} 秒后重试。`
      : "请求过于频繁，请稍后重试。";
    case 503: return "服务繁忙或资料暂不可用，请稍后重试。";
    default: return "请求未能完成，请稍后重试。";
  }
}

export function apiError(error) {
  if (error instanceof Error && /\p{Script=Han}/u.test(error.message)) return error.message;
  if (error instanceof SyntaxError) return "收到的数据格式有误，请稍后重试。";
  return "连接失败，请检查网络后重试。";
}

export function apiHint(error, subject) {
  return `${subject}加载失败：${apiError(error)}`;
}

/** Keep AbortError intact so a superseded request never shows a failure. */
export async function request(url, init) {
  const response = await fetch(url, init);
  if (!response.ok) throw new Error(responseMessage(response.status, response.headers.get("Retry-After")));
  return response;
}
