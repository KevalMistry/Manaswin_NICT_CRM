import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import api from '../services/api'
import type { User } from '../types'
import { apiErrorMessage } from '../utils/apiErrors'
import { getStoredUser } from '../utils/auth'

type DataType = 'students' | 'enquiries'
type Branch = { id: number; name: string; code: string }
type ArchiveImport = {
  id: number
  data_type: DataType
  original_filename: string
  branch_id: number
  columns: string[]
  record_count: number
  created_at: string
}
type ArchiveRecord = {
  id: number
  import_id: number
  row_number: number
  data: Record<string, unknown>
}
type ArchiveRecordsResponse = {
  columns: string[]
  total: number
  offset: number
  limit: number
  items: ArchiveRecord[]
}

const PAGE_SIZE = 50
const TYPE_LABELS: Record<DataType, string> = {
  students: 'Students',
  enquiries: 'Enquiries',
}

function DataArchivePage() {
  const user = getStoredUser() as User | null
  const isSuperAdmin = user?.role_name === 'Super Admin'
  const [branches, setBranches] = useState<Branch[]>([])
  const [branchId, setBranchId] = useState(user?.branch_id ? String(user.branch_id) : '')
  const [dataType, setDataType] = useState<DataType>('students')
  const [typeFilter, setTypeFilter] = useState<'all' | DataType>('all')
  const [file, setFile] = useState<File | null>(null)
  const [imports, setImports] = useState<ArchiveImport[]>([])
  const [selectedImportId, setSelectedImportId] = useState<number | null>(null)
  const [records, setRecords] = useState<ArchiveRecordsResponse | null>(null)
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [selectedRecord, setSelectedRecord] = useState<ArchiveRecord | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const selectedImport = useMemo(
    () => imports.find((archiveImport) => archiveImport.id === selectedImportId) ?? null,
    [imports, selectedImportId],
  )

  useEffect(() => {
    if (!isSuperAdmin) return
    void api.get<Branch[]>('/api/branches')
      .then(({ data }) => setBranches(data))
      .catch((requestError: unknown) => setError(apiErrorMessage(requestError, 'Could not load branches.')))
  }, [isSuperAdmin])

  const loadImports = useCallback(async () => {
    setIsLoading(true)
    setError('')
    try {
      const { data } = await api.get<ArchiveImport[]>('/api/data-archive/imports', {
        params: { data_type: typeFilter === 'all' ? undefined : typeFilter, limit: 200 },
      })
      setImports(data)
      setSelectedImportId((current) =>
        data.some((archiveImport) => archiveImport.id === current) ? current : data[0]?.id ?? null,
      )
    } catch (requestError) {
      setError(apiErrorMessage(requestError, 'Could not load archived imports.'))
    } finally {
      setIsLoading(false)
    }
  }, [typeFilter])

  useEffect(() => {
    const timer = window.setTimeout(() => void loadImports(), 0)
    return () => window.clearTimeout(timer)
  }, [loadImports])

  useEffect(() => {
    let active = true
    const timer = window.setTimeout(() => {
      if (!selectedImportId) {
        setRecords(null)
        return
      }
      setRecords(null)
      void api.get<ArchiveRecordsResponse>(`/api/data-archive/imports/${selectedImportId}/records`, {
        params: { search: search.trim() || undefined, offset, limit: PAGE_SIZE },
      })
        .then(({ data }) => {
          if (active) setRecords(data)
        })
        .catch((requestError: unknown) => {
          if (active) setError(apiErrorMessage(requestError, 'Could not load archived records.'))
        })
    }, search ? 250 : 0)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [offset, search, selectedImportId])

  function chooseImport(archiveImport: ArchiveImport) {
    setSelectedImportId(archiveImport.id)
    setOffset(0)
    setSearch('')
    setSelectedRecord(null)
    setError('')
  }

  async function submitUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) {
      setError('Choose a CSV or Excel file to upload.')
      return
    }
    if (isSuperAdmin && !branchId) {
      setError('Select the branch this archive belongs to.')
      return
    }

    setIsUploading(true)
    setError('')
    setMessage('')
    const formData = new FormData()
    formData.append('data_type', dataType)
    if (isSuperAdmin) formData.append('branch_id', branchId)
    formData.append('file', file)
    try {
      const { data: archiveImport } = await api.post<ArchiveImport>(
        '/api/data-archive/imports',
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } },
      )
      setMessage(`Imported ${archiveImport.record_count} ${TYPE_LABELS[archiveImport.data_type].toLowerCase()} records.`)
      setFile(null)
      const input = document.getElementById('archive-file') as HTMLInputElement | null
      if (input) input.value = ''
      await loadImports()
      setSelectedImportId(archiveImport.id)
      setTypeFilter('all')
      setOffset(0)
      setSearch('')
    } catch (requestError) {
      setError(apiErrorMessage(requestError, 'The file could not be imported.'))
    } finally {
      setIsUploading(false)
    }
  }

  async function exportRecords() {
    if (!selectedImport) return
    setError('')
    try {
      const { data } = await api.get<Blob>(
        `/api/data-archive/imports/${selectedImport.id}/export`,
        { params: { search: search.trim() || undefined }, responseType: 'blob' },
      )
      const url = URL.createObjectURL(data)
      const link = document.createElement('a')
      link.href = url
      link.download = `archive-${selectedImport.id}-records.csv`
      link.click()
      URL.revokeObjectURL(url)
    } catch (requestError) {
      setError(apiErrorMessage(requestError, 'Could not export archived records.'))
    }
  }

  return (
    <div>
      <div className="page-heading module-heading">
        <div>
          <div className="eyebrow">LEGACY DATA</div>
          <h1>Data archive</h1>
          <p>Upload and search historical student and enquiry records without changing live CRM data.</p>
        </div>
      </div>

      {error && <div className="inline-error" role="alert">{error}</div>}
      {message && <div className="success-message" role="status">{message}</div>}

      <section className="data-panel archive-upload-panel">
        <div className="section-title">
          <div>
            <div className="eyebrow">ADD AN ARCHIVE</div>
            <h2>Upload a CSV or Excel file</h2>
          </div>
        </div>
        <form className="archive-upload-form" onSubmit={(event) => void submitUpload(event)}>
          <div className="field">
            <label htmlFor="archive-type">Records in this file</label>
            <select id="archive-type" value={dataType} onChange={(event) => setDataType(event.target.value as DataType)}>
              <option value="students">Students</option>
              <option value="enquiries">Enquiries</option>
            </select>
          </div>
          {isSuperAdmin && (
            <div className="field">
              <label htmlFor="archive-branch">Branch</label>
              <select id="archive-branch" value={branchId} onChange={(event) => setBranchId(event.target.value)} required>
                <option value="">Select a branch</option>
                {branches.map((branch) => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
            </div>
          )}
          <div className="field archive-file-field">
            <label htmlFor="archive-file">File</label>
            <input
              accept=".csv,.xls,.xlsx"
              id="archive-file"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              required
              type="file"
            />
            <small className="field-hint">Maximum 15 MB. Excel imports read the first worksheet. Each upload is kept as a separate archive.</small>
          </div>
          <button className="primary-button" disabled={isUploading} type="submit">
            {isUploading ? 'Uploading…' : 'Upload archive'}
          </button>
        </form>
      </section>

      <div className="archive-layout">
        <section className="data-panel archive-import-panel">
          <div className="section-title archive-list-heading">
            <div>
              <div className="eyebrow">SAVED UPLOADS</div>
              <h2>Imports</h2>
            </div>
            <select
              aria-label="Filter imports by record type"
              className="archive-filter"
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value as 'all' | DataType)}
            >
              <option value="all">All types</option>
              <option value="students">Students</option>
              <option value="enquiries">Enquiries</option>
            </select>
          </div>
          {isLoading ? (
            <div className="table-state" role="status">Loading imports…</div>
          ) : imports.length === 0 ? (
            <div className="table-state">
              <strong>No archive uploads yet</strong>
              <p>Upload a file to make its historical records searchable here.</p>
            </div>
          ) : (
            <div className="archive-import-list">
              {imports.map((archiveImport) => (
                <button
                  aria-pressed={archiveImport.id === selectedImportId}
                  className={`archive-import-item${archiveImport.id === selectedImportId ? ' selected' : ''}`}
                  key={archiveImport.id}
                  onClick={() => chooseImport(archiveImport)}
                  type="button"
                >
                  <span className="archive-import-icon">{archiveImport.data_type === 'students' ? '♙' : '☎'}</span>
                  <span className="archive-import-copy">
                    <strong>{archiveImport.original_filename}</strong>
                    <small>{TYPE_LABELS[archiveImport.data_type]} · {archiveImport.record_count} records · Branch #{archiveImport.branch_id}</small>
                    <small>{new Date(archiveImport.created_at).toLocaleString()}</small>
                  </span>
                </button>
              ))}
            </div>
          )}
        </section>

        <section className="data-panel archive-record-panel">
          <div className="section-title archive-record-heading">
            <div>
              <div className="eyebrow">ARCHIVED RECORDS</div>
              <h2>{selectedImport ? selectedImport.original_filename : 'Select an import'}</h2>
            </div>
            <button className="secondary-button" disabled={!selectedImport || !records?.total} onClick={() => void exportRecords()} type="button">
              Export CSV
            </button>
          </div>
          {selectedImport ? (
            <>
              <div className="archive-record-toolbar">
                <label className="search-box">
                  <span aria-hidden="true">⌕</span>
                  <input
                    aria-label="Search archived records"
                    onChange={(event) => {
                      setSearch(event.target.value)
                      setOffset(0)
                    }}
                    placeholder="Search this import…"
                    type="search"
                    value={search}
                  />
                </label>
                <span className="result-count">{records?.total ?? 0} records</span>
              </div>
              {!records ? (
                <div className="table-state" role="status">Loading records…</div>
              ) : records.items.length === 0 ? (
                <div className="table-state"><strong>No matching records</strong><p>Try a different search term.</p></div>
              ) : (
                <>
                  <div className="table-wrap">
                    <table className="archive-record-table">
                      <thead>
                        <tr>
                          {records.columns.map((column) => <th key={column}>{column}</th>)}
                          <th>Details</th>
                        </tr>
                      </thead>
                      <tbody>
                        {records.items.map((record) => (
                          <tr key={record.id}>
                            {records.columns.map((column) => (
                              <td className="archive-cell" key={column}>{String(record.data[column] ?? '') || '—'}</td>
                            ))}
                            <td><button className="row-link" onClick={() => setSelectedRecord(record)} type="button">View</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="archive-pagination">
                    <span>Showing {offset + 1}–{Math.min(offset + records.items.length, records.total)} of {records.total}</span>
                    <div>
                      <button className="secondary-button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))} type="button">Previous</button>
                      <button className="secondary-button" disabled={offset + PAGE_SIZE >= records.total} onClick={() => setOffset(offset + PAGE_SIZE)} type="button">Next</button>
                    </div>
                  </div>
                </>
              )}
            </>
          ) : (
            <div className="table-state"><strong>Choose an import</strong><p>Archived rows will appear here.</p></div>
          )}
        </section>
      </div>

      {selectedRecord && selectedImport && (
        <div className="modal-backdrop" onClick={() => setSelectedRecord(null)} role="presentation">
          <section
            aria-labelledby="archive-record-title"
            aria-modal="true"
            className="modal-card archive-detail-modal"
            onClick={(event) => event.stopPropagation()}
            role="dialog"
          >
            <div className="modal-header">
              <div>
                <div className="eyebrow">{TYPE_LABELS[selectedImport.data_type]} · ROW {selectedRecord.row_number}</div>
                <h2 id="archive-record-title">Archived record</h2>
              </div>
              <button aria-label="Close record details" className="close-button" onClick={() => setSelectedRecord(null)} type="button">×</button>
            </div>
            <dl className="archive-detail-list">
              {selectedImport.columns.map((column) => (
                <div key={column}>
                  <dt>{column}</dt>
                  <dd>{String(selectedRecord.data[column] ?? '—')}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      )}
    </div>
  )
}

export default DataArchivePage
