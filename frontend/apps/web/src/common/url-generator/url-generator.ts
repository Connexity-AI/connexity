import { emptyParser } from '@/common/url-generator/parsers';
import { createTypedLink } from '@/common/url-generator/typed-links';

import type { AuthType } from '@/common/url-generator/types';
import type { Route } from 'next';

export class UrlGenerator {
  static home() {
    return '/' as Route;
  }

  // ── One workspace ──
  // Every page of a workspace has the workspace first in its path, so a link opens in
  // the workspace it is about (plans/2026-11-29-link-opens-workspace.md).

  /** Work; with an agent, its question cards open under its waiting row. */
  static work(workspace: string, answerAgentId?: string) {
    const answer = answerAgentId ? `?answer=${answerAgentId}` : '';
    return `/${workspace}/work/${answer}` as Route;
  }

  static agents(workspace: string) {
    return `/${workspace}/agents/` as Route;
  }

  static agent(workspace: string, id: string) {
    return `/${workspace}/agents/${id}/` as Route;
  }

  /** One tab of an agent's page, as Work's Done rows link. */
  static agentTab(workspace: string, id: string, tab: 'spec' | 'tests' | 'calls' | 'issues') {
    return `/${workspace}/agents/${id}/?tab=${tab}` as Route;
  }

  static calls(workspace: string) {
    return `/${workspace}/calls/` as Route;
  }

  static call(workspace: string, id: string, atSeconds?: number) {
    const at = atSeconds != null ? `?t=${Math.floor(atSeconds)}` : '';
    return `/${workspace}/calls/${id}/${at}` as Route;
  }

  static issues(workspace: string) {
    return `/${workspace}/issues/` as Route;
  }

  /** Settings › Alerts, the only section of workspace settings so far. */
  static alerts(workspace: string) {
    return `/${workspace}/settings/` as Route;
  }

  static alert(workspace: string, id: string) {
    return `/${workspace}/settings/alerts/${id}/` as Route;
  }

  /** A new alert; from an issue, with that issue named. */
  static newAlert(workspace: string, issueId?: string) {
    const issue = issueId ? `?issue=${issueId}` : '';
    return `/${workspace}/settings/alerts/new/${issue}` as Route;
  }

  /** Issues of one area (a category key) over the same period and agent, as the
   * Dashboard's area rows link. */
  static issuesInArea(
    workspace: string,
    category: string,
    options?: { period?: string; agent?: string | null }
  ) {
    const query = new URLSearchParams({ category });
    if (options?.period) query.set('period', options.period);
    if (options?.agent) query.set('agent', options.agent);
    return `/${workspace}/issues/?${query.toString()}` as Route;
  }

  /** One agent's open critical issues over a period (on one version when given), as the
   * Agents list and the agent Overview link their critical count. */
  static criticalIssues(
    workspace: string,
    agent: string,
    period?: string,
    version?: string | null
  ) {
    const query = new URLSearchParams({ agent, severity: 'critical' });
    if (period && period !== '30d') query.set('period', period);
    if (version) query.set('version', version);
    return `/${workspace}/issues/?${query.toString()}` as Route;
  }

  /** The Dashboard, for all agents or one, over a period. */
  static dashboard(workspace: string, options?: { period?: string; agent?: string }) {
    const query = new URLSearchParams();
    if (options?.period && options.period !== '30d') query.set('period', options.period);
    if (options?.agent) query.set('agent', options.agent);
    const tail = query.toString();
    return `/${workspace}/dashboard/${tail ? `?${tail}` : ''}` as Route;
  }

  static issue(workspace: string, id: string) {
    return `/${workspace}/issues/${id}/` as Route;
  }

  static issueCalls(workspace: string, id: string) {
    return `/${workspace}/calls/?issue=${id}` as Route;
  }

  // ── Outside a workspace ──

  static account() {
    return '/account/' as Route;
  }

  static agency(section?: 'workspaces' | 'billing' | 'slack') {
    return (section ? `/agency/?section=${section}` : '/agency/') as Route;
  }

  // ── Auth ──

  static login({ options, values }: AuthType = {}) {
    const route = '/login/' as Route;
    return createTypedLink(route, emptyParser, options)(values);
  }

  static register({ options, values }: AuthType = {}) {
    const route = '/register/' as Route;
    return createTypedLink(route, emptyParser, options)(values);
  }

  static invite(token: string) {
    return `/invite/${token}/` as Route;
  }

  static forgotPassword() {
    return '/forgot-password/' as Route;
  }

  /** The page an assistant opens, with its request as the query. */
  static connect(query: string) {
    return `/connect/?${query}` as Route;
  }

  // ── API ──

  static apiClientProxy() {
    return '/api/client-proxy/' as Route;
  }
}
