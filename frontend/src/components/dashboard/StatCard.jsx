export default function StatCard({ label, angka }) {
  return (
    <div className="card">
      <span className="redup">{label}</span>
      <b className="angka">{angka}</b>
    </div>
  );
}
