import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { deleteAllData, exportData } from '../../lib/api'
import { localDay } from '../../lib/dates'
import { Button } from '../../ui/Button'
import { Modal } from '../../ui/Modal'
import '../me/MePage.css'
import '../rules/rules.css'

function DeleteDialog({ onClose }: { onClose: () => void }) {
  const cache = useQueryClient()
  const [text, setText] = useState('')
  const [done, setDone] = useState(false)
  const mutation = useMutation({
    mutationFn: deleteAllData,
    onSuccess: async () => {
      await cache.resetQueries()
      setDone(true)
    },
  })
  if (done) return <p role="status">All your data was deleted</p>
  return (
    <Modal className="modal-box fields" label="Delete all my data" busy={mutation.isPending} onClose={onClose}>
      <p>This permanently deletes everything you have logged. This cannot be undone.</p>
      <label>
        Type DELETE to confirm
        <input
          value={text}
          disabled={mutation.isPending}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <Button
        variant="danger"
        disabled={text !== 'DELETE' || mutation.isPending}
        onClick={() => mutation.mutate()}
      >
        Delete everything
      </Button>
      <Button variant="secondary" disabled={mutation.isPending} onClick={onClose}>
        Cancel
      </Button>
      {mutation.error && <p role="alert">{mutation.error.message}</p>}
    </Modal>
  )
}

function download(filename: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export function YourData() {
  const [deleting, setDeleting] = useState(false)
  const exportMutation = useMutation({
    mutationFn: exportData,
    onSuccess: (result) => download(`foodcoach-export-${localDay()}.json`, result),
  })

  return (
    <section className="your-data" aria-label="Your data">
      <h2>Your data</h2>
      <div className="rows">
        <div className="row"><span>Download everything</span>
          <Button variant="secondary" aria-label="Export my data" disabled={exportMutation.isPending} onClick={() => exportMutation.mutate()}>Export</Button></div>
        <div className="row"><span>Delete everything</span>
          <Button variant="danger" aria-label="Delete all my data" onClick={() => setDeleting(true)}>Delete</Button></div>
      </div>
      {exportMutation.error && <p role="alert">{exportMutation.error.message}</p>}
      {deleting && <DeleteDialog onClose={() => setDeleting(false)} />}
    </section>
  )
}
