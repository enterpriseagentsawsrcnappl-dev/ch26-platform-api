import { render, screen } from '@testing-library/react';
import { fireEvent } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BarRow, Card, CountUp, EmptyState, ErrorBanner, PageHeader, Skeleton, Spinner, StatusPill } from './ui';
import { Icon } from './icons';
import { ApiError } from '../api/client';

describe('ui primitives', () => {
  it('renders the page header with eyebrow, subtitle and actions', () => {
    render(<PageHeader eyebrow="Platform" title="Title here" subtitle="Sub" actions={<button type="button">Act</button>} />);
    expect(screen.getByRole('heading', { level: 1, name: 'Title here' })).toBeTruthy();
    expect(screen.getByText('Platform')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Act' })).toBeTruthy();
  });

  it('renders a card with a title and an aside', () => {
    render(<Card title="Heading" aside={<span>aside text</span>}>body</Card>);
    expect(screen.getByRole('heading', { name: 'Heading' })).toBeTruthy();
    expect(screen.getByText('aside text')).toBeTruthy();
    expect(screen.getByText('body')).toBeTruthy();
  });

  it('uses the status as a data attribute and the label as text', () => {
    const { container } = render(<><StatusPill status="active" /><StatusPill status="failed_hard" label="custom" /></>);
    expect(container.querySelector('[data-status="active"]')?.textContent).toBe('active');
    expect(screen.getByText('custom')).toBeTruthy();
    expect(container.querySelector('[data-status="failed_hard"]')?.className).toContain('pill-neutral');
  });

  it('shows the error envelope and calls retry', () => {
    const onRetry = vi.fn();
    render(<ErrorBanner error={new ApiError(500, { code: 'BOOM', message: 'Broke' })} onRetry={onRetry} />);
    expect(screen.getByRole('alert').textContent).toContain('Broke (BOOM)');
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalled();
  });

  it('renders nothing for an empty error', () => {
    const { container } = render(<ErrorBanner error={null} />);
    expect(container.textContent).toBe('');
  });

  it('renders an empty state, a skeleton and a spinner', () => {
    render(<EmptyState title="Empty" text="Nothing here" icon="api" />);
    expect(screen.getByRole('heading', { name: 'Empty' })).toBeTruthy();
    render(<Skeleton lines={2} />);
    expect(screen.getByRole('status', { name: 'Loading' })).toBeTruthy();
    render(<Spinner label="Working" />);
    expect(screen.getByText('Working')).toBeTruthy();
  });

  it('shows the final number at once under reduced motion', () => {
    render(<CountUp value={42} />);
    expect(screen.getByText('42')).toBeTruthy();
  });

  it('exposes a bar as a meter with a clamped value', () => {
    render(<BarRow label="Share" value={150} max={100} display="150" tone="warn" />);
    const meter = screen.getByRole('meter', { name: 'Share' });
    expect(meter.getAttribute('aria-valuenow')).toBe('100');
  });

  it('renders an icon with the chosen name', () => {
    const { container } = render(<Icon name="shield" size={12} />);
    expect(container.querySelector('svg')?.getAttribute('width')).toBe('12');
  });
});
