import test from 'node:test';
import assert from 'node:assert/strict';

import {
  resolvePollUpdateSenderId,
  resolveWhatsAppSenderId,
} from './bridge_helpers.js';

test('LID-addressed DM poll vote via messages.upsert matches typed message senderId', () => {
  const lidChat = '267383306489914@lid';
  const phoneJid = '19175395595@s.whatsapp.net';

  const typedSenderId = resolveWhatsAppSenderId(lidChat, phoneJid);
  const pollSenderId = resolvePollUpdateSenderId({
    key: { id: 'poll-1', remoteJid: lidChat, participant: typedSenderId },
    update: { pollUpdates: [{ pollUpdateMessageKey: { id: 'vote-1', remoteJid: lidChat } }] },
    senderId: typedSenderId,
  });

  assert.equal(typedSenderId, phoneJid);
  assert.equal(pollSenderId, typedSenderId);
});

test('LID-addressed DM poll vote via messages.update resolves remoteJidAlt on key or vote key', () => {
  const lidChat = '267383306489914@lid';
  const phoneJid = '19175395595@s.whatsapp.net';

  const fromKeyAlt = resolvePollUpdateSenderId({
    key: { id: 'poll-1', remoteJid: lidChat, remoteJidAlt: phoneJid },
    update: { pollUpdates: [{ pollUpdateMessageKey: { id: 'vote-1', remoteJid: lidChat } }] },
  });
  assert.equal(fromKeyAlt, phoneJid);

  const fromVoteKeyAlt = resolvePollUpdateSenderId({
    key: { id: 'poll-1', remoteJid: lidChat },
    update: { pollUpdates: [{ pollUpdateMessageKey: { id: 'vote-1', remoteJid: lidChat, remoteJidAlt: phoneJid } }] },
  });
  assert.equal(fromVoteKeyAlt, phoneJid);
});

test('LID-addressed DM poll vote via messages.update falls back to lidToPhone mapping', () => {
  const lidChat = '267383306489914@lid';
  const lidToPhone = { '267383306489914': '19175395595' };

  const fromMap = resolvePollUpdateSenderId({
    key: { id: 'poll-1', remoteJid: lidChat },
    update: { pollUpdates: [{ pollUpdateMessageKey: { id: 'vote-1', remoteJid: lidChat } }] },
    lidToPhone,
  });
  assert.equal(fromMap, '19175395595@s.whatsapp.net');
});

test('Group poll vote resolves voter participantAlt or lidToPhone without using poll creator or remoteJidAlt', () => {
  const groupJid = '120363000000000000@g.us';
  const creatorLid = '111111111111111@lid';
  const voterLid = '222222222222222:4@lid';
  const voterPhone = '15550001111@s.whatsapp.net';

  const withAlt = resolvePollUpdateSenderId({
    key: {
      id: 'poll-2',
      remoteJid: groupJid,
      participant: creatorLid,
      participantAlt: '19999999999@s.whatsapp.net',
      remoteJidAlt: '18888888888@s.whatsapp.net',
    },
    update: {
      pollUpdates: [{
        pollUpdateMessageKey: {
          id: 'vote-2',
          remoteJid: groupJid,
          participant: voterLid,
          participantAlt: voterPhone,
        },
      }],
    },
  });
  assert.equal(withAlt, voterPhone);

  const withMap = resolvePollUpdateSenderId({
    key: { id: 'poll-2', remoteJid: groupJid, participant: creatorLid },
    update: {
      pollUpdates: [{
        pollUpdateMessageKey: {
          id: 'vote-2',
          remoteJid: groupJid,
          participant: voterLid,
        },
      }],
    },
    lidToPhone: { '222222222222222': '15550001111' },
  });
  assert.equal(withMap, voterPhone);

  // When voteKey has its own participant without participantAlt, never borrow key.participantAlt (different person).
  const noBorrow = resolvePollUpdateSenderId({
    key: {
      id: 'poll-2',
      remoteJid: groupJid,
      participant: creatorLid,
      participantAlt: '19999999999@s.whatsapp.net',
    },
    update: {
      pollUpdates: [{
        pollUpdateMessageKey: {
          id: 'vote-2',
          remoteJid: groupJid,
          participant: voterLid,
        },
      }],
    },
  });
  assert.equal(noBorrow, '222222222222222@lid');
});

test('Phone-addressed DM and device-qualified JIDs preserve normalized phone identity', () => {
  const phoneJid = '19175395595@s.whatsapp.net';
  const sender = resolvePollUpdateSenderId({
    key: { id: 'poll-3', remoteJid: '19175395595:7@s.whatsapp.net' },
    update: { pollUpdates: [{ pollUpdateMessageKey: { id: 'vote-3', remoteJid: phoneJid } }] },
  });
  assert.equal(sender, phoneJid);
});
