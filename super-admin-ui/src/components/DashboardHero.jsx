import React from "react";
import "./DashboardHero.css";

export default function DashboardHero({
  label,
  title,
  highlight,
  description,
  tags = [],
  stats = [],
  brand = "PLATFORM",
  footer = "Platform performance",
  onRefresh
}) {
  return (
    <section className="nx-hero">
      <div className="nx-hero-content">
        <div className="nx-hero-eyebrow">
          <span className="nx-hero-dot" />
          {label}
        </div>

        <h1>
          {title} <span>{highlight}</span>
        </h1>

        <p>{description}</p>

        <div className="nx-hero-tags">
          {tags.map(tag => (
            <span key={tag}>✦ {tag}</span>
          ))}
        </div>
      </div>

      <div className="nx-hero-art" aria-hidden="true">
        <div className="nx-orbit nx-orbit-one" />
        <div className="nx-orbit nx-orbit-two" />
        <div className="nx-orbit nx-orbit-three" />

        <div className="nx-hero-logo">
          <strong>N</strong>
          <b>NETRYX</b>
          <small>{brand}</small>
        </div>

        {stats.slice(0, 2).map((stat, index) => (
          <div key={stat.label}
            className={`nx-float nx-float-${index}`}>
            <span>{stat.label}</span>
            <strong>{stat.value}</strong>
            <small>↗ {stat.note}</small>
          </div>
        ))}
      </div>

      <div className="nx-hero-footer">
        <span>{footer}</span>
        {onRefresh ? (
          <button onClick={onRefresh}>Refresh overview ↗</button>
        ) : (
          <span>One clear view of your business ↗</span>
        )}
      </div>
    </section>
  );
}
