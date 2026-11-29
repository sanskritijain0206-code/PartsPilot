import React, { useState, useEffect } from 'react';
import {
  Layers,
  Plus,
  Upload,
  Trash2,
  Search,
  Cpu,
  Zap,
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Edit,
  Sparkles,
  RefreshCw,
  Info,
} from 'lucide-react';
import { apiService } from '../services/api';
import { InventoryItem, CatalogItem } from '../types';

interface InventoryPageProps {
  onNavigate: (tab: string, id?: string) => void;
  onInventoryUpdated?: () => void;
}

export const InventoryPage: React.FC<InventoryPageProps> = ({ onNavigate, onInventoryUpdated }) => {
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [search, setSearch] = useState<string>('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');

  // Add Item Modal
  const [showAddModal, setShowAddModal] = useState<boolean>(false);
  const [newItemName, setNewItemName] = useState<string>('');
  const [newItemQty, setNewItemQty] = useState<number>(1);
  const [newItemCat, setNewItemCat] = useState<string>('sensor');
  const [matchedCatalog, setMatchedCatalog] = useState<CatalogItem | null>(null);

  // Import Modal
  const [showImportModal, setShowImportModal] = useState<boolean>(false);
  const [rawImportText, setRawImportText] = useState<string>('');
  const [importStatus, setImportStatus] = useState<string>('');

  const fetchInventory = async () => {
    setLoading(true);
    try {
      const data = await apiService.getInventory(
        categoryFilter === 'all' ? undefined : categoryFilter,
        search || undefined
      );
      setItems(data);
      if (onInventoryUpdated) onInventoryUpdated();
    } catch (err) {
      console.error('Failed to fetch inventory:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchInventory();
  }, [categoryFilter, search]);

  // Live catalog lookup on name change
  useEffect(() => {
    if (!newItemName.trim() || newItemName.length < 2) {
      setMatchedCatalog(null);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const match = await apiService.lookupCatalogMatch(newItemName.trim());
        setMatchedCatalog(match);
        if (match && match.category) {
          setNewItemCat(match.category);
        }
      } catch {
        setMatchedCatalog(null);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [newItemName]);

  const handleAddItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newItemName.trim()) return;
    try {
      await apiService.createInventoryItem({
        component_name: newItemName.trim(),
        quantity: newItemQty,
        category: newItemCat,
      });
      setShowAddModal(false);
      setNewItemName('');
      setNewItemQty(1);
      setMatchedCatalog(null);
      fetchInventory();
    } catch (err) {
      alert('Failed to add component to inventory.');
    }
  };

  const handleDeleteItem = async (id: string, name: string) => {
    if (!window.confirm(`Remove '${name}' from inventory?`)) return;
    try {
      await apiService.deleteInventoryItem(id);
      fetchInventory();
    } catch (err) {
      alert('Failed to delete item.');
    }
  };

  const handleClearAll = async () => {
    if (!window.confirm('Are you sure you want to clear your entire component inventory?')) return;
    try {
      await apiService.clearInventory();
      fetchInventory();
    } catch (err) {
      alert('Failed to clear inventory.');
    }
  };

  const handleImport = async () => {
    if (!rawImportText.trim()) return;
    try {
      setImportStatus('Importing components...');
      const res = await apiService.importInventory({ raw_content: rawImportText });
      setImportStatus(`Successfully imported ${res.imported_count} components!`);
      setTimeout(() => {
        setShowImportModal(false);
        setRawImportText('');
        setImportStatus('');
        fetchInventory();
      }, 1000);
    } catch (err: any) {
      setImportStatus(`Import failed: ${err.response?.data?.detail || err.message}`);
    }
  };

  const handleLoadSampleInventory = async () => {
    const sampleCsv = `component_name,quantity,category
Arduino Uno R3,1,microcontroller
HC-SR04 Ultrasonic Sensor,1,sensor
SG90 Micro Servo,1,actuator
External 5V Power Supply,1,power
220 ohm Resistor,5,passive
Jumper Wires,20,other`;
    try {
      await apiService.importInventory({ raw_content: sampleCsv });
      fetchInventory();
    } catch (err) {
      alert('Failed to load sample inventory.');
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
        <div>
          <div className="flex items-center space-x-3 mb-2">
            <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <Layers className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-white tracking-tight">Electronic Component Inventory</h1>
              <p className="text-sm text-slate-400">
                Manage the microcontrollers, sensors, actuators, and power sources you own.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center flex-wrap gap-2.5">
          <button
            onClick={() => setShowAddModal(true)}
            className="flex items-center space-x-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-cyan-600 hover:bg-cyan-500 text-slate-950 shadow-lg shadow-cyan-600/20 transition"
          >
            <Plus className="w-4 h-4" />
            <span>Add Component</span>
          </button>

          <button
            onClick={() => setShowImportModal(true)}
            className="flex items-center space-x-2 px-3.5 py-2.5 rounded-xl text-sm font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
          >
            <Upload className="w-4 h-4" />
            <span>Import CSV/JSON</span>
          </button>

          <button
            onClick={() => onNavigate('discover')}
            className="flex items-center space-x-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-emerald-600 hover:bg-emerald-500 text-slate-950 shadow-lg shadow-emerald-600/20 transition"
          >
            <Sparkles className="w-4 h-4" />
            <span>Discover Projects</span>
          </button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-4 bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
        <div className="relative w-full sm:w-96">
          <Search className="absolute left-3.5 top-3 w-4 h-4 text-slate-500" />
          <input
            type="text"
            placeholder="Search component name or model..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-10 pr-4 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500 transition"
          />
        </div>

        <div className="flex items-center space-x-2 w-full sm:w-auto overflow-x-auto pb-1 sm:pb-0">
          {['all', 'microcontroller', 'sensor', 'actuator', 'display', 'power', 'passive'].map((cat) => (
            <button
              key={cat}
              onClick={() => setCategoryFilter(cat)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition ${
                categoryFilter === cat
                  ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/30'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800'
              }`}
            >
              {cat}
            </button>
          ))}
          {items.length > 0 && (
            <button
              onClick={handleClearAll}
              className="px-3 py-1.5 rounded-lg text-xs font-medium text-rose-400 hover:bg-rose-500/10 transition ml-2"
              title="Delete all items"
            >
              Clear All
            </button>
          )}
        </div>
      </div>

      {/* Component Grid */}
      {loading ? (
        <div className="py-20 text-center">
          <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin mx-auto mb-3" />
          <p className="text-slate-400 text-sm">Loading your inventory...</p>
        </div>
      ) : items.length === 0 ? (
        <div className="bg-slate-900/40 border border-slate-800 border-dashed rounded-2xl p-12 text-center">
          <div className="w-16 h-16 rounded-2xl bg-cyan-500/10 text-cyan-400 flex items-center justify-center mx-auto mb-4">
            <Cpu className="w-8 h-8" />
          </div>
          <h3 className="text-lg font-semibold text-white mb-2">No Components in Inventory</h3>
          <p className="text-sm text-slate-400 max-w-md mx-auto mb-6">
            Add the parts you have lying around (e.g. Arduino Uno, ultrasonic sensor, servo motor, jumper wires)
            so PartsPilot can verify what projects you can build!
          </p>
          <div className="flex justify-center gap-3">
            <button
              onClick={() => setShowAddModal(true)}
              className="px-4 py-2 rounded-xl text-sm font-semibold bg-cyan-600 hover:bg-cyan-500 text-slate-950 transition"
            >
              Add First Component
            </button>
            <button
              onClick={handleLoadSampleInventory}
              className="px-4 py-2 rounded-xl text-sm font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
            >
              Load Sample Kit (Uno + HC-SR04 + Servo)
            </button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {items.map((item) => (
            <div
              key={item.id}
              className="bg-slate-900 border border-slate-800 rounded-xl p-5 hover:border-slate-700 transition flex flex-col justify-between shadow-lg"
            >
              <div>
                <div className="flex items-start justify-between mb-3">
                  <div className="flex items-center space-x-2">
                    <span
                      className={`px-2 py-0.5 rounded-full text-xs font-mono uppercase font-semibold ${
                        item.category === 'microcontroller'
                          ? 'bg-purple-500/10 text-purple-400 border border-purple-500/20'
                          : item.category === 'sensor'
                          ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/20'
                          : item.category === 'actuator'
                          ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20'
                          : item.category === 'power'
                          ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                          : 'bg-slate-800 text-slate-300'
                      }`}
                    >
                      {item.category}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 font-mono">
                      Qty: {item.quantity}
                    </span>
                  </div>

                  <button
                    onClick={() => handleDeleteItem(item.id, item.component_name)}
                    className="text-slate-500 hover:text-rose-400 transition"
                    title="Remove item"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>

                <h3 className="text-base font-bold text-white mb-1 tracking-tight">{item.component_name}</h3>
                {item.model && <p className="text-xs font-mono text-slate-400 mb-2">{item.model}</p>}

                {/* Electrical Spec Badges */}
                <div className="flex flex-wrap gap-1.5 mt-3 pt-3 border-t border-slate-800/80 text-xs">
                  {item.logic_voltage && (
                    <span className="px-2 py-0.5 rounded bg-slate-800/80 text-slate-300 font-mono flex items-center gap-1">
                      <Zap className="w-3 h-3 text-amber-400" />
                      {item.logic_voltage}V Logic
                    </span>
                  )}
                  {item.current_draw_ma && (
                    <span className="px-2 py-0.5 rounded bg-slate-800/80 text-slate-300 font-mono">
                      {item.current_draw_ma} mA
                    </span>
                  )}
                  {item.requires_external_power && (
                    <span className="px-2 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/20 font-mono flex items-center gap-1">
                      <AlertTriangle className="w-3 h-3 text-amber-400" />
                      Ext Power Req
                    </span>
                  )}
                </div>
              </div>

              {/* Status footer */}
              <div className="mt-4 pt-3 border-t border-slate-800/60 flex items-center justify-between text-xs text-slate-400">
                <span className="flex items-center gap-1">
                  {item.spec_status === 'VERIFIED_DATASHEET' ? (
                    <>
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                      <span className="text-emerald-400 font-medium">Verified Datasheet</span>
                    </>
                  ) : item.spec_status === 'USER_PROVIDED' ? (
                    <>
                      <Info className="w-3.5 h-3.5 text-cyan-400" />
                      <span className="text-cyan-400">User Specs</span>
                    </>
                  ) : (
                    <>
                      <AlertTriangle className="w-3.5 h-3.5 text-slate-400" />
                      <span>Uncataloged</span>
                    </>
                  )}
                </span>

                {item.datasheet_url && (
                  <span className="text-slate-500 truncate max-w-[140px]" title={item.datasheet_url}>
                    {item.datasheet_url}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Add Component Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h2 className="text-lg font-bold text-white flex items-center gap-2">
                <Plus className="w-5 h-5 text-cyan-400" />
                Add Electronic Component
              </h2>
              <button
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-white transition"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleAddItem} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">
                  Component Name or Part Number
                </label>
                <input
                  type="text"
                  placeholder="e.g. Arduino Uno, HC-SR04, SG90, DHT11, SSD1306..."
                  value={newItemName}
                  onChange={(e) => setNewItemName(e.target.value)}
                  required
                  autoFocus
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500 transition"
                />
              </div>

              {/* Verified Catalog Match Preview */}
              {matchedCatalog && (
                <div className="bg-cyan-950/20 border border-cyan-500/30 rounded-xl p-3.5 text-xs text-slate-300 space-y-1">
                  <div className="flex items-center justify-between font-semibold text-cyan-400">
                    <span className="flex items-center gap-1.5">
                      <CheckCircle2 className="w-4 h-4 text-cyan-400" />
                      Matched in Verified Catalog: {matchedCatalog.name}
                    </span>
                    <span className="font-mono">{matchedCatalog.category}</span>
                  </div>
                  <p className="text-slate-400">
                    Voltage: {matchedCatalog.voltage_min}V - {matchedCatalog.voltage_max}V | Logic: {matchedCatalog.logic_voltage}V | Current: {matchedCatalog.current_draw_ma}mA
                  </p>
                  {matchedCatalog.requires_external_power && (
                    <p className="text-amber-400 font-medium">
                      ⚠️ Requires external dedicated power supply (high current draw).
                    </p>
                  )}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">
                    Category
                  </label>
                  <select
                    value={newItemCat}
                    onChange={(e) => setNewItemCat(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-cyan-500 capitalize"
                  >
                    <option value="microcontroller">Microcontroller</option>
                    <option value="sensor">Sensor</option>
                    <option value="actuator">Actuator (Servo, Motor)</option>
                    <option value="display">Display</option>
                    <option value="power">Power Supply / Battery</option>
                    <option value="passive">Passive (Resistors, etc.)</option>
                    <option value="input">Input (Button, Potentiometer)</option>
                    <option value="other">Other / Wiring</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">
                    Quantity
                  </label>
                  <input
                    type="number"
                    min="1"
                    value={newItemQty}
                    onChange={(e) => setNewItemQty(Math.max(1, parseInt(e.target.value) || 1))}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2 text-sm text-slate-200 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-3 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2 rounded-xl text-sm font-medium text-slate-400 hover:bg-slate-800 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-5 py-2 rounded-xl text-sm font-semibold bg-cyan-600 hover:bg-cyan-500 text-slate-950 shadow-lg shadow-cyan-600/20 transition"
                >
                  Add to Inventory
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Import Modal */}
      {showImportModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h2 className="text-lg font-bold text-white flex items-center gap-2">
                <Upload className="w-5 h-5 text-cyan-400" />
                Import Component Inventory
              </h2>
              <button
                onClick={() => setShowImportModal(false)}
                className="text-slate-400 hover:text-white transition"
              >
                ✕
              </button>
            </div>

            <p className="text-xs text-slate-400">
              Paste CSV text (with headers <code>component_name,quantity,category</code>) or JSON array.
            </p>

            <textarea
              rows={8}
              value={rawImportText}
              onChange={(e) => setRawImportText(e.target.value)}
              placeholder={`component_name,quantity,category\nArduino Uno R3,1,microcontroller\nHC-SR04,1,sensor\nSG90 Servo,1,actuator\n5V Power Supply,1,power`}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 font-mono text-xs text-slate-200 placeholder-slate-600 focus:outline-none focus:border-cyan-500"
            />

            {importStatus && (
              <p className="text-xs text-cyan-400 font-medium">{importStatus}</p>
            )}

            <div className="flex justify-end gap-3 pt-3 border-t border-slate-800">
              <button
                onClick={() => setShowImportModal(false)}
                className="px-4 py-2 rounded-xl text-sm font-medium text-slate-400 hover:bg-slate-800 transition"
              >
                Cancel
              </button>
              <button
                onClick={handleImport}
                disabled={!rawImportText.trim()}
                className="px-5 py-2 rounded-xl text-sm font-semibold bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-slate-950 transition"
              >
                Start Import
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
