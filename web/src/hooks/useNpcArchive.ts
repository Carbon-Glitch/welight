import { useEffect, useState } from 'react';

import { fetchNpcArchive } from '../lib/chatApi';
import type { NpcArchive } from '../lib/types';

export function useNpcArchive(npcId: string | null | undefined) {
  const [state, setState] = useState<{
    npcId: string | null;
    archive: NpcArchive | null;
    loading: boolean;
  }>({ npcId: null, archive: null, loading: false });

  useEffect(() => {
    if (!npcId) {
      return;
    }

    let mounted = true;
    fetchNpcArchive(npcId)
      .then((nextArchive) => {
        if (!mounted) return;
        setState({ npcId, archive: nextArchive, loading: false });
      })
      .catch(() => {
        if (!mounted) return;
        setState({ npcId, archive: null, loading: false });
      });

    return () => {
      mounted = false;
    };
  }, [npcId]);

  if (!npcId) {
    return { archive: null, loading: false };
  }

  if (state.npcId !== npcId) {
    return { archive: null, loading: true };
  }

  return { archive: state.archive, loading: state.loading };
}
