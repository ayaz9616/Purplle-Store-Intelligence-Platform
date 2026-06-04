export default function Loading() {
  return (
    <div style={{ padding: 24, fontFamily: 'Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif' }}>
      <div
        style={{
          height: 10,
          width: 220,
          borderRadius: 999,
          background: 'linear-gradient(90deg, rgba(106,27,154,0.15), rgba(156,39,176,0.25), rgba(106,27,154,0.15))',
          backgroundSize: '200% 100%',
          animation: 'bb-loading 1.1s ease-in-out infinite',
        }}
      />
    </div>
  );
}

