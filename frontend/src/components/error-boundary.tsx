"use client";

import { Component, type ReactNode } from "react";

/** Contains a rendering error to one part of the page. Remount (new `key`) to retry. */
export class ErrorBoundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    console.error("Part of the page couldn't be shown", error);
  }

  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}
